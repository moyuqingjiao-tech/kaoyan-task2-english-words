"""第三关统一配置：数据库路径、前端目录、初始数据文件路径集中在此处。"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
FRONTEND_DIR = BASE_DIR / "frontend"
INITIAL_WORDS_PATH = DATA_DIR / "initial_words.json"
DEFAULT_DB_PATH = DATA_DIR / "words.db"

# 测试可通过环境变量把数据库指向临时文件，绝不污染正式库
DB_ENV_VAR = "ELT_TASK3_DB_PATH"


def get_db_path() -> Path:
    custom = os.environ.get(DB_ENV_VAR)
    return Path(custom) if custom else DEFAULT_DB_PATH
