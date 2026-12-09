"""集中配置：模型服务、路径、限制。

所有外部可变量都从环境变量读取，密钥绝不写进源码。
"""
from __future__ import annotations

import os
from pathlib import Path

try:  # 本地 .env 可选，缺失不影响运行
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
except Exception:  # pragma: no cover - dotenv 未安装时静默跳过
    pass


BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
FRONTEND_DIR = BASE_DIR / "frontend"
DEFAULT_PROFILE_PATH = DATA_DIR / "profile.json"
INITIAL_PROFILE_PATH = DATA_DIR / "profile.initial.json"

# 环境变量名集中声明，测试用它做 monkeypatch，避免散落字面量
BASE_URL_ENV = "LLM_BASE_URL"
API_KEY_ENV = "LLM_API_KEY"
MODEL_ENV = "LLM_MODEL"
TIMEOUT_ENV = "LLM_TIMEOUT"
PROFILE_PATH_ENV = "ELT_TASK4_PROFILE_PATH"
PROVIDER_ENV = "ELT_TASK4_PROVIDER"

# 无密钥时的兜底网关（OpenAI 兼容、可真实调用），仅作演示与验收默认值
FALLBACK_BASE_URL = "https://text.pollinations.ai/openai"
FALLBACK_MODEL = "openai"

DEFAULT_TIMEOUT = 60.0
MAX_REPAIR_ATTEMPTS = 2

# 输入长度限制（隐私与安全要求：用户输入做基本长度和格式限制）
MAX_TOPIC_LENGTH = 60
MAX_BODY_LENGTH = 3000
MAX_WORD_LENGTH = 32
MAX_PROFILE_WORDS = 2000
MAX_GRAMMAR_RULES = 200


def get_profile_path() -> Path:
    """档案文件路径；测试用环境变量指向临时文件。"""
    custom = os.environ.get(PROFILE_PATH_ENV)
    if custom:
        return Path(custom)
    return DEFAULT_PROFILE_PATH


def get_timeout() -> float:
    raw = os.environ.get(TIMEOUT_ENV)
    if not raw:
        return DEFAULT_TIMEOUT
    try:
        value = float(raw)
    except ValueError:
        return DEFAULT_TIMEOUT
    return value if value > 0 else DEFAULT_TIMEOUT


def get_base_url() -> str:
    return (os.environ.get(BASE_URL_ENV) or "").strip() or FALLBACK_BASE_URL


def get_api_key() -> str:
    return (os.environ.get(API_KEY_ENV) or "").strip()


def get_model() -> str:
    return (os.environ.get(MODEL_ENV) or "").strip() or FALLBACK_MODEL


def provider_is_mock() -> bool:
    """测试通过环境变量强制使用 Mock Provider。"""
    return (os.environ.get(PROVIDER_ENV) or "").strip().lower() == "mock"


def safe_config_summary() -> dict:
    """对外暴露的配置摘要：只说明是否已配置，绝不回显密钥。"""
    base_url = get_base_url()
    key = get_api_key()
    return {
        "provider": "mock" if provider_is_mock() else "openai-compatible",
        "model": get_model(),
        "base_url_host": base_url.split("//")[-1].split("/")[0],
        "api_key_configured": bool(key),
        "timeout_seconds": get_timeout(),
    }
