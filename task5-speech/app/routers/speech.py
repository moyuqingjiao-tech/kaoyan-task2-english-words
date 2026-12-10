"""语音 API 路由：TTS / ASR / 发音评测 / 跟读练习。

三条硬规则：
1. 三项能力各自独立端点，各自独立调用真实服务，互不冒充。
2. 失败必须说清是哪一项失败（capability 字段），不把失败伪装成成功。
3. 同一段录音重复提交返回同一份结果并标 duplicate，不重复计费也不重复算分。
"""
from __future__ import annotations

import hashlib
import json
import time
import uuid
from collections import OrderedDict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, JSONResponse

from ..audio import AudioError, decode_audio
from ..config import settings
from ..providers import (
    get_asr_provider,
    get_pronunciation_provider,
    get_tts_provider,
)
from ..providers.base import ProviderUnavailable
from ..schemas import (
    ASRResponse,
    AudioMeta,
    ErrorDetail,
    ErrorResponse,
    HealthResponse,
    PracticeResponse,
    PronunciationResponse,
    TTSRequest,
    TTSResponse,
)

router = APIRouter(prefix="/api", tags=["speech"])

# 重复提交缓存：key=(capability, sha256, 目标句) -> 结果
_CACHE: OrderedDict[tuple[str, str, str], dict[str, Any]] = OrderedDict()
_CACHE_MAX = 128


def _cache_get(key: tuple[str, str, str]) -> dict[str, Any] | None:
    if key in _CACHE:
        _CACHE.move_to_end(key)
        return json.loads(json.dumps(_CACHE[key]))
    return None


def _cache_put(key: tuple[str, str, str], value: dict[str, Any]) -> None:
    _CACHE[key] = json.loads(json.dumps(value))
    _CACHE.move_to_end(key)
    while len(_CACHE) > _CACHE_MAX:
        _CACHE.popitem(last=False)


def _error(capability: str, code: str, message: str, provider: str | None = None,
           hint: str | None = None, status: int = 400) -> JSONResponse:
    body = ErrorResponse(
        error=ErrorDetail(code=code, capability=capability, provider=provider,
                          message=message, hint=hint)
    )
    return JSONResponse(status_code=status, content=body.model_dump())


async def _read_upload(file: UploadFile) -> bytes:
    """读上传文件，带体积上限；超限直接 413。"""
    limit = settings.max_upload_bytes
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise AudioError("audio_too_large", f"上传文件超过 {limit} 字节上限")
    return data


def _audio_meta(info, sha: str) -> AudioMeta:
    return AudioMeta(
        duration=info.duration,
        container=info.container,
        sample_rate=info.sample_rate,
        channels=info.channels,
        snr_db=info.snr_db,
        sha256=sha,
        warnings=info.warnings,
    )


def _append_report(kind: str, payload: dict[str, Any]) -> None:
    """把每次真实调用追加到 reports/real-calls.jsonl，供报告核对。"""
    path = Path(settings.reports_dir, "real-calls.jsonl")
    record = {"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"), "kind": kind, **payload}
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


# ---------------------------------------------------------------- 能力与声音

@router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse(
        status="ok",
        tts=get_tts_provider().capabilities(),
        asr=get_asr_provider().capabilities(),
        pronunciation=get_pronunciation_provider().capabilities(),
    )


@router.get("/tts/voices")
async def tts_voices() -> dict[str, Any]:
    try:
        voices = await get_tts_provider().voices()
    except ProviderUnavailable as exc:
        return _error("tts", exc.code, exc.reason, exc.provider, "稍后重试或切换到备份 Provider", 503)
    except ValueError as exc:
        return _error("tts", "bad_config", str(exc), None, None, 500)
    locales = sorted({v["locale"] for v in voices})
    return {"provider": get_tts_provider().name, "count": len(voices),
            "locales": locales, "voices": voices}


# ---------------------------------------------------------------- TTS

@router.post("/tts", response_model=TTSResponse)
async def tts(req: TTSRequest):
    provider = get_tts_provider()
    t0 = time.time()
    try:
        result = await provider.synthesize(req.text, req.voice, req.rate)
    except ProviderUnavailable as exc:
        return _error("tts", exc.code, exc.reason, exc.provider,
                      "检查网络后重试；或把 T5_TTS_PROVIDER 切成 google", 503)
    except ValueError as exc:
        return _error("tts", "invalid_request", str(exc), provider.name, None, 422)

    _append_report("tts", {
        "provider": result.provider, "model": result.model, "voice": result.voice,
        "locale": result.locale, "rate": result.rate, "chars": result.chars,
        "format": result.audio_format, "bytes": len(result.audio),
        "latency_ms": int((time.time() - t0) * 1000), "filename": result.filename,
        "text": result.text,
    })
    return TTSResponse(
        provider=result.provider, model=result.model, voice=result.voice, locale=result.locale,
        rate=result.rate, audio_format=result.audio_format, chars=result.chars,
        latency_ms=result.latency_ms, filename=result.filename,
        audio_url=f"/api/tts/audio/{result.filename}", text=result.text,
    )


@router.get("/tts/audio/{filename}")
async def tts_audio(filename: str):
    # 只允许读 samples 目录下的文件，防止路径穿越
    safe = Path(filename).name
    path = Path(settings.samples_dir, safe)
    if not path.is_file():
        return _error("tts", "audio_not_found", f"没有找到音频文件 {safe}", None, None, 404)
    return FileResponse(path, media_type="audio/mpeg", filename=safe)


# ---------------------------------------------------------------- ASR

@router.post("/asr", response_model=ASRResponse)
async def asr(file: UploadFile = File(...)):
    provider = get_asr_provider()
    try:
        raw = await _read_upload(file)
        info = decode_audio(
            raw, target_sr=settings.target_sample_rate,
            min_seconds=settings.min_audio_seconds, max_seconds=settings.max_audio_seconds,
            max_bytes=settings.max_upload_bytes,
        )
    except AudioError as exc:
        return _error("asr", exc.code, exc.message, provider.name,
                      "请上传 wav/mp3 等常见格式，时长 0.3–60 秒", 
                      413 if exc.code == "audio_too_large" else 422)

    sha = hashlib.sha256(raw).hexdigest()
    key = ("asr", sha, "")
    hit = _cache_get(key)
    if hit:
        hit["audio"] = _audio_meta(info, sha).model_dump()
        hit["duplicate"] = True
        return ASRResponse(**hit)

    t0 = time.time()
    try:
        result = await provider.transcribe(info.pcm, info.sample_rate)
    except ProviderUnavailable as exc:
        return _error("asr", exc.code, exc.reason, exc.provider, "稍后重试", 503)

    body = {
        "provider": result.provider, "model": result.model, "language": result.language,
        "text": result.text, "status": result.status, "status_reason": result.status_reason,
        "avg_confidence": result.avg_confidence,
        "words": [{"word": w.word, "start": round(w.start, 2), "end": round(w.end, 2),
                   "probability": round(w.probability, 3)} for w in result.words],
        "latency_ms": int((time.time() - t0) * 1000),
        "audio": _audio_meta(info, sha).model_dump(),
        "duplicate": False,
    }
    _cache_put(key, {**body, "audio": body["audio"]})
    _append_report("asr", {
        "provider": result.provider, "model": result.model, "status": result.status,
        "sha256": sha[:16], "duration": info.duration, "snr_db": info.snr_db,
        "avg_confidence": result.avg_confidence, "text": result.text,
        "latency_ms": body["latency_ms"],
    })
    return ASRResponse(**body)


# ---------------------------------------------------------------- 发音评测

async def _assess(target_text: str, raw: bytes, info) -> tuple[dict[str, Any], bool]:
    sha = hashlib.sha256(raw).hexdigest()
    key = ("pron", sha, target_text.strip().lower())
    hit = _cache_get(key)
    if hit:
        hit["audio"] = _audio_meta(info, sha).model_dump()
        hit["duplicate"] = True
        return hit, True

    provider = get_pronunciation_provider()
    t0 = time.time()
    meta = {"duration": info.duration, "snr_db": info.snr_db, "container": info.container}
    result = await provider.assess(target_text, info.pcm, info.sample_rate, meta)
    body = result.to_dict()
    body["latency_ms"] = int((time.time() - t0) * 1000) if not body.get("latency_ms") else body["latency_ms"]
    body["audio"] = _audio_meta(info, sha).model_dump()
    body["duplicate"] = False
    _cache_put(key, body)
    _append_report("pronunciation", {
        "provider": result.provider, "model": result.model, "sha256": sha[:16],
        "overall": result.overall, "accuracy": result.accuracy, "fluency": result.fluency,
        "completeness": result.completeness, "reliable": result.reliable,
        "confidence_level": result.confidence.get("level"),
        "phoneme_count": len(result.phonemes), "issue_count": len(result.issues),
        "target_text": target_text, "latency_ms": body["latency_ms"],
    })
    return body, False


@router.post("/pronunciation", response_model=PronunciationResponse)
async def pronunciation(
    file: UploadFile = File(...),
    target_text: str = Form(..., min_length=1, max_length=300),
):
    provider = get_pronunciation_provider()
    try:
        raw = await _read_upload(file)
        info = decode_audio(
            raw, target_sr=settings.target_sample_rate,
            min_seconds=settings.min_audio_seconds, max_seconds=settings.max_audio_seconds,
            max_bytes=settings.max_upload_bytes,
        )
    except AudioError as exc:
        return _error("pronunciation", exc.code, exc.message, provider.name,
                      "请上传 wav/mp3 等常见格式，时长 0.3–60 秒",
                      413 if exc.code == "audio_too_large" else 422)
    try:
        body, _dup = await _assess(target_text, raw, info)
    except ProviderUnavailable as exc:
        return _error("pronunciation", exc.code, exc.reason, exc.provider,
                      "检查密钥/网络，或在 .env 里把 T5_PRONUNCIATION_PROVIDER 切回 local_rule", 503)
    except ValueError as exc:
        return _error("pronunciation", "invalid_request", str(exc), provider.name, None, 422)
    return PronunciationResponse(**body)


# ---------------------------------------------------------------- 跟读练习（ASR + 评测分别调用）

@router.post("/practice", response_model=PracticeResponse)
async def practice(
    file: UploadFile = File(...),
    target_text: str = Form(..., min_length=1, max_length=300),
):
    try:
        raw = await _read_upload(file)
        info = decode_audio(
            raw, target_sr=settings.target_sample_rate,
            min_seconds=settings.min_audio_seconds, max_seconds=settings.max_audio_seconds,
            max_bytes=settings.max_upload_bytes,
        )
    except AudioError as exc:
        return _error("practice", exc.code, exc.message, None,
                      "请上传 wav/mp3 等常见格式，时长 0.3–60 秒",
                      413 if exc.code == "audio_too_large" else 422)

    sha = hashlib.sha256(raw).hexdigest()
    asr_body, pron_body = None, None

    # 1) ASR 独立调用
    asr_provider = get_asr_provider()
    try:
        asr_result = await asr_provider.transcribe(info.pcm, info.sample_rate)
        asr_body = {
            "provider": asr_result.provider, "model": asr_result.model,
            "language": asr_result.language, "text": asr_result.text,
            "status": asr_result.status, "status_reason": asr_result.status_reason,
            "avg_confidence": asr_result.avg_confidence,
            "words": [{"word": w.word, "start": round(w.start, 2), "end": round(w.end, 2),
                       "probability": round(w.probability, 3)} for w in asr_result.words],
            "latency_ms": asr_result.latency_ms,
            "audio": _audio_meta(info, sha).model_dump(), "duplicate": False,
        }
    except ProviderUnavailable as exc:
        asr_body = {"error": exc.code, "reason": exc.reason, "provider": exc.provider}

    # 2) 发音评测独立调用（失败不影响上面 ASR 结果的展示）
    try:
        pron_body, _dup = await _assess(target_text, raw, info)
    except ProviderUnavailable as exc:
        pron_body = {"error": exc.code, "reason": exc.reason, "provider": exc.provider}
    except ValueError as exc:
        pron_body = {"error": "invalid_request", "reason": str(exc)}

    record_id = uuid.uuid4().hex[:12]
    audio_name = f"practice-{record_id}.{info.container}"
    Path(settings.recordings_dir, audio_name).write_bytes(raw)
    record = {
        "record_id": record_id,
        "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "target_text": target_text,
        "audio_file": audio_name,
        "audio_duration": info.duration,
        "audio_snr_db": info.snr_db,
        "sha256": sha,
        "asr": asr_body,
        "pronunciation": pron_body,
    }
    with Path(settings.reports_dir, "practice-records.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")

    # 两部分都失败 → 503，明确告诉用户两项都没成
    if "error" in asr_body and "error" in pron_body:
        return _error("practice", "both_failed",
                      f"识别与评测都失败：asr={asr_body['error']}, pron={pron_body['error']}",
                      None, "两项能力同时不可用，请检查环境后重试", 503)

    return PracticeResponse(
        target_text=target_text,
        asr=ASRResponse(**asr_body) if "error" not in asr_body else _failed_asr(asr_body, info, sha),
        pronunciation=(
            PronunciationResponse(**pron_body) if "error" not in pron_body
            else _failed_pron(pron_body, info, sha)
        ),
        record_id=record_id,
    )


def _failed_asr(body: dict[str, Any], info, sha: str) -> ASRResponse:
    """单项失败也要给出结构完整的结果，用 status=failed 明示，不伪造文本。"""
    return ASRResponse(
        provider=body.get("provider") or "unknown", model="", language="en", text="",
        status="failed", status_reason=body.get("reason", "识别服务不可用"),
        avg_confidence=None, words=[], latency_ms=0, audio=_audio_meta(info, sha),
    )


def _failed_pron(body: dict[str, Any], info, sha: str) -> PronunciationResponse:
    return PronunciationResponse(
        provider=body.get("provider") or "unknown", model="", overall=None, accuracy=None,
        fluency=None, completeness=None, words=[], phonemes=[],
        issues=[body.get("reason", "发音评测服务不可用")],
        confidence={"level": "none", "reasons": [body.get("reason", "服务不可用")]},
        reliable=False,
        disclosures={"not_provided": "本次未取得评分"},
        raw={"error": body.get("error")}, latency_ms=0, audio=_audio_meta(info, sha),
    )


@router.get("/records")
async def records(limit: int = Query(default=20, ge=1, le=200)) -> dict[str, Any]:
    path = Path(settings.reports_dir, "practice-records.jsonl")
    if not path.is_file():
        return {"count": 0, "records": []}
    lines = path.read_text(encoding="utf-8").strip().splitlines()[-limit:]
    items = []
    for line in lines:
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        items.append({
            "record_id": rec.get("record_id"),
            "ts": rec.get("ts"),
            "target_text": rec.get("target_text"),
            "asr_text": (rec.get("asr") or {}).get("text"),
            "overall": (rec.get("pronunciation") or {}).get("overall"),
            "accuracy": (rec.get("pronunciation") or {}).get("accuracy"),
            "fluency": (rec.get("pronunciation") or {}).get("fluency"),
            "completeness": (rec.get("pronunciation") or {}).get("completeness"),
        })
    items.reverse()
    return {"count": len(items), "records": items}
