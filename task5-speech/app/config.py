"""第五关语音模块配置。

所有密钥只从环境变量读取（前缀 T5_），不写入代码、不进 Git。
"""
from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(BASE_DIR / ".env",),
        env_prefix="T5_",
        extra="ignore",
    )

    # --- Provider 选择（支持运行时替换服务商） ---
    tts_provider: str = "edge"
    asr_provider: str = "whisper"
    pronunciation_provider: str = "local_rule"

    # --- 本地模型 ---
    # 只用 tiny.en 时，干净合成音也会把 "three" 写成 "3"、逐词置信度只有 0.42–0.95；
    # 换 base.en 后同一段音频识别为 "Three"、平均置信度 0.916（实测，见 reports/calibration.md）
    whisper_model: str = "base.en"
    whisper_device: str = "cpu"
    whisper_compute_type: str = "int8"
    models_dir: Path = BASE_DIR / "models"

    # --- 目录 ---
    samples_dir: Path = BASE_DIR / "samples"
    recordings_dir: Path = BASE_DIR / "recordings"
    reports_dir: Path = BASE_DIR / "reports"
    frontend_dir: Path = BASE_DIR / "frontend"

    # --- 音频约束 ---
    max_audio_seconds: float = 60.0
    min_audio_seconds: float = 0.30
    max_upload_bytes: int = 25 * 1024 * 1024
    target_sample_rate: int = 16000

    # --- 质量门槛（低于门槛一律降级，不给高分） ---
    asr_low_confidence: float = 0.60
    asr_usable_confidence: float = 0.55
    snr_good_db: float = 15.0
    snr_bad_db: float = 8.0

    # --- 超时 ---
    tts_timeout: float = 30.0
    asr_timeout: float = 120.0
    pronunciation_timeout: float = 60.0

    # --- 付费/需申请的第三方发音评测（留接口，未配置则明确报错） ---
    iflytek_app_id: str = ""
    iflytek_api_key: str = ""
    iflytek_api_secret: str = ""
    tencent_secret_id: str = ""
    tencent_secret_key: str = ""

    def ensure_dirs(self) -> None:
        for d in (self.samples_dir, self.recordings_dir, self.reports_dir, self.models_dir):
            d.mkdir(parents=True, exist_ok=True)


settings = Settings()
settings.ensure_dirs()
