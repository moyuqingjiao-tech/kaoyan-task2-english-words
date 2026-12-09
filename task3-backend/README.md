# 第三关：后端 API、数据库与前后端连接

本目录是独立的全栈小应用，**不改动第二关**的 `frontend/`、`data/`、`docs/` 等成果。第二关已通过的源码保持原样。

- 后端：Python 3.11+ / FastAPI / Uvicorn / Pydantic
- 数据库：SQLite，文件 `task3-backend/data/words.db`
- 前端：`task3-backend/frontend/`，只通过 HTTP API 读写，不硬编码单词数据
- 测试：pytest（独立临时数据库）+ 真实浏览器 A–J

## 目录结构

```
task3-backend/
├── backend/
│   ├── config.py            # 数据库/前端路径集中配置
│   ├── database.py          # 连接、建表、初始化标记与首次导入
│   ├── models.py            # 数据库行模型
│   ├── schemas.py           # Pydantic 请求/响应校验
│   ├── crud.py              # 参数化 SQL 增删改查
│   ├── main.py              # FastAPI 应用、异常处理、静态前端
│   └── routers/words.py     # API 路由
├── frontend/                # index.html / style.css / app.js
├── data/                    # words.db、initial_words.json
├── tests/                   # conftest.py / test_api.py / pytest-result.txt
├── screenshots/             # A–J 真实浏览器截图
├── requirements.txt
├── README.md
└── test-report.md
```

## 安装与启动

```bash
cd task3-backend
python -m pip install -r requirements.txt
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8001
```

- 前端页面：<http://127.0.0.1:8001/>
- 接口文档：<http://127.0.0.1:8001/docs>
- 健康检查：<http://127.0.0.1:8001/api/health>
- 停止服务：在运行 uvicorn 的终端按 `Ctrl+C`

## 数据库配置

路径只在 `backend/config.py` 的 `get_db_path()` 中读取，默认 `task3-backend/data/words.db`。测试通过环境变量 `ELT_TASK3_DB_PATH` 指向临时文件，绝不污染正式库。

- 表 `words`：`id` 自增主键，`word`/`meaning`/`part_of_speech`/`example` 均非空，`created_at`/`updated_at` 时间戳。
- 表 `app_meta`：初始化状态标记 `initial_words_imported`，用于区分「首次建库」与「用户主动删空后重启」。
- 唯一索引 `idx_words_word_lower ON words(lower(word))`：数据库层面拦截大小写不同的重复英文单词。
- 初始化规则：标记缺失时，全新空库导入 `data/initial_words.json`；旧库已有数据则只补标记、不动数据；标记已存在则**绝不重新导入**（用户删空的词库重启后仍为空）。**不删除、不重建已有数据库**。

## API 接口清单

| 方法 | 路径 | 说明 | 主要状态码 |
|---|---|---|---|
| GET | `/api/health` | 健康检查 | 200 |
| GET | `/api/words` | 全部单词；`?q=` 按英文或中文搜索 | 200 |
| GET | `/api/words/{id}` | 按 ID 查询 | 200 / 404 |
| POST | `/api/words` | 新增 | 201 / 409 / 422 |
| PUT | `/api/words/{id}` | 修改四个字段 | 200 / 404 / 409 / 422 |
| DELETE | `/api/words/{id}` | 删除 | 204 / 404 |
| GET | `/docs` | FastAPI 自动接口文档 | 200 |

错误响应形如 `{"detail": "..."}`，不含 Python 堆栈。

## 自动化测试

```bash
cd task3-backend
python -m pytest -q
```

23 项真实运行结果见 `tests/pytest-result.txt`，逐项说明见 `test-report.md`。

## 范围限制

本关**不开发** AI 接口、阅读/听力/口语模块、用户登录、小程序、云端部署、支付等功能。
