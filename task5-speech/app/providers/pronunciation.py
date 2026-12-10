"""发音评测 Provider 实现。

本关的现实约束：能给出真音素级评分的三家（讯飞 ISE / 腾讯云智聆 / Azure）
都要注册、实名，Azure 还要外币卡。用户选择「自建 + 留接口」，于是：
  - local_rule：现在就能跑，分数可解释、边界写清楚
  - iflytek / tencent：接口留好，填密钥即可切换；代码未经验证，capabilities 里如实标注
"""
from __future__ import annotations

import asyncio
import time
from typing import Any

import numpy as np

from ..config import settings
from ..scoring import assess_from_asr
from .base import (
    ASRProvider,
    PronunciationProvider,
    PronunciationResult,
    ProviderUnavailable,
)


class LocalRulePronunciationProvider(PronunciationProvider):
    """本地规则评分：ASR 词级置信度 + CMU 音素相似度 + 时间特征。

    这是「真实计算」，不是 Mock：每次评分都依赖对本次录音的真实识别结果。
    但它不是第三方发音评测服务，这一点在 disclosures 里明确写死。
    """

    name = "local_rule"

    def __init__(self, asr: ASRProvider) -> None:
        self._asr = asr

    async def assess(
        self, target_text: str, pcm: np.ndarray, sample_rate: int, audio_meta: dict[str, Any]
    ) -> PronunciationResult:
        if not target_text or not target_text.strip():
            raise ValueError("缺少目标句文本，无法评分")
        t0 = time.time()
        asr = await self._asr.transcribe(pcm, sample_rate)
        result = assess_from_asr(target_text, asr, audio_meta, settings)
        result.latency_ms = int((time.time() - t0) * 1000)
        result.raw["asr"] = asr.to_dict()
        return result

    def capabilities(self) -> dict[str, Any]:
        from ..phonetics import describe_phoneme_table

        return {
            "provider": self.name,
            "verified": True,
            "requires_api_key": False,
            "is_third_party_service": False,
            "scores_provided": {
                "overall": True,
                "accuracy": True,
                "fluency": True,
                "completeness": True,
                "word_level": True,
                "phoneme_level": "partial",
                "prosody": False,
            },
            "how_scores_are_computed": (
                "accuracy = 逐词分（识别置信度分段映射 / 替换词按音素相似度）的均值；"
                "fluency = 语速与停顿惩罚；completeness = 对齐命中的目标词比例；"
                "overall = 0.55*accuracy + 0.25*fluency + 0.20*completeness，再按录音质量封顶。"
            ),
            "phoneme_table": describe_phoneme_table(),
            "refuses_when": [
                "未识别到任何词 → 全部按 0 分并标记 low",
                "信噪比 < 8dB 或识别置信度 < 0.55 → 总分封顶 60",
                "漏读比例 > 60% → 总分封顶 60",
            ],
            "limitations": [
                "不是考试级音素评分，无法给出逐音素独立分数与语调/重音评价",
                "依赖 whisper tiny.en 的识别质量，重口音可能先被识别错再被扣分",
            ],
            "docs": "见 task5-speech/reference/service-survey.md 第 4.3 节",
        }


class _RemoteScaffold(PronunciationProvider):
    """需密钥的第三方发音评测：接口留好但未验证，绝不假装能跑。"""

    name = "remote"
    docs = ""
    display = ""

    def _missing_keys(self) -> list[str]:
        raise NotImplementedError

    async def assess(
        self, target_text: str, pcm: np.ndarray, sample_rate: int, audio_meta: dict[str, Any]
    ) -> PronunciationResult:
        missing = self._missing_keys()
        if missing:
            raise ProviderUnavailable(
                self.name,
                f"未配置密钥：{', '.join(missing)}；请先在 .env 里填好再切换 Provider",
                "not_configured",
            )
        raise ProviderUnavailable(
            self.name,
            "已检测到密钥，但本 Provider 的签名/请求流程尚未用真实账号验证过，"
            "为避免返回编造的分数，这里直接拒绝调用。需要启用请让开发者先做一次真实联调。",
            "unverified_implementation",
        )

    def capabilities(self) -> dict[str, Any]:
        return {
            "provider": self.name,
            "display": self.display,
            "verified": False,
            "requires_api_key": True,
            "missing_keys": self._missing_keys(),
            "status": "scaffold_only",
            "note": (
                "接口已按官方文档留好，但没有任何一次真实调用验证；"
                "在未完成真实联调前，调用会明确报错而不是返回假分数。"
            ),
            "docs": self.docs,
        }


class IflytekPronunciationProvider(_RemoteScaffold):
    name = "iflytek"
    display = "科大讯飞 语音评测 ISE（音素级，实名后 1 万次/90 天免费）"
    docs = "https://www.xfyun.cn/doc/Ise/IseAPI.html"

    def _missing_keys(self) -> list[str]:
        missing = []
        if not settings.iflytek_app_id:
            missing.append("T5_IFLYTEK_APP_ID")
        if not settings.iflytek_api_key:
            missing.append("T5_IFLYTEK_API_KEY")
        if not settings.iflytek_api_secret:
            missing.append("T5_IFLYTEK_API_SECRET")
        return missing


class TencentSOEProvider(_RemoteScaffold):
    name = "tencent"
    display = "腾讯云 智聆口语评测（音素级，0.005 元/次）"
    docs = "https://cloud.tencent.com/document/product/884"

    def _missing_keys(self) -> list[str]:
        missing = []
        if not settings.tencent_secret_id:
            missing.append("T5_TENCENT_SECRET_ID")
        if not settings.tencent_secret_key:
            missing.append("T5_TENCENT_SECRET_KEY")
        return missing
