# 第四关：大模型接入、AI 教学引擎与知识边界控制

给孩子写英语短文的 AI 老师，但**写什么由家长的知识档案决定**，而且**是否合规由程序独立判定**，
不听模型自述。

- 家长设定：已掌握词汇白名单、已允许语法白名单
- 系统生成：调用真实大模型，让孩子读得懂的短文
- 系统校验：独立取词、独立查语法，超纲就返修，最多 2 次，超了就**明确拒绝**

## 目录结构

```
task4-ai/
├── app/
│   ├── main.py              # FastAPI 入口 + 统一错误处理
│   ├── config.py            # 环境变量、路径、限额
│   ├── schemas.py           # Pydantic 数据契约
│   ├── store.py             # 知识档案存储（原子写、版本号、导入导出）
│   ├── providers/
│   │   ├── base.py          # Provider 抽象 + 错误分类
│   │   ├── openai_compat.py # OpenAI 兼容实现（可换任意厂商）
│   │   └── mock.py          # 测试用脚本化 Provider
│   ├── prompt_builder.py    # 系统提示 + 边界清单 + 返修提示
│   ├── vocab.py             # 词汇边界校验
│   ├── grammar.py           # 语法边界校验（三态）
│   ├── engine.py            # 生成 → 校验 → 修复编排
│   └── routers/             # health / profile / reading
├── frontend/                # 单页界面（生成、检查、导入导出）
├── data/                    # profile.initial.json（种子档案）
├── tests/                   # 36 项自动化测试
├── docs/                    # Prompt 设计、词汇规则、语法局限
├── real-model-runs/         # 真实模型测试记录
├── run_real_model.py        # 真实模型三主题 + 五案例脚本
├── requirements.txt
├── .env.example
└── .gitignore
```

## 启动

```bash
cd task4-ai
pip install -r requirements.txt
cp .env.example .env      # 按需填写模型服务，不填则用内置免密钥网关
python -m uvicorn app.main:app --host 127.0.0.1 --port 8003
```

- 页面：<http://127.0.0.1:8003/>
- 接口文档：<http://127.0.0.1:8003/docs>
- 健康检查：<http://127.0.0.1:8003/api/health>

## 模型服务怎么配

后端只依赖「OpenAI 兼容」接口，**换厂商不改教学逻辑**：

| 服务 | `.env` 里填 |
|---|---|
| OpenAI | `LLM_BASE_URL=https://api.openai.com/v1`、`LLM_MODEL=gpt-4o-mini`、`LLM_API_KEY=sk-...` |
| DeepSeek | `LLM_BASE_URL=https://api.deepseek.com/v1`、`LLM_MODEL=deepseek-chat` |
| Moonshot | `LLM_BASE_URL=https://api.moonshot.cn/v1`、`LLM_MODEL=moonshot-v1-8k` |
| 任意自建网关 | 填自己的地址与模型名 |

不填 `LLM_BASE_URL` 时使用内置免密钥兼容网关（免费层限速每 IP 每 45 秒 1 次，
Provider 已自动节流）。**密钥只放 `.env`，`.env` 在 `.gitignore` 里，不进仓库、不进日志、不进响应。**

## API

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/health` | 服务与模型配置状态（不含密钥）、档案版本、语法能力说明 |
| GET | `/api/profile` | 孩子知识档案 + 版本号 |
| PUT | `/api/profile` | 整份替换档案（版本号自增） |
| GET | `/api/profile/export` | 导出档案 JSON |
| POST | `/api/profile/import` | 导入档案；结构非法返回 400 且**原档案不变** |
| POST | `/api/reading/generate` | 生成并校验：`{topic, target_length, new_word_count}` |
| POST | `/api/reading/validate` | 独立检查一篇已有文章：`{title, content}` |

生成结果的 `status` 三种：`passed` / `rejected` / `manual_review`，附词汇与语法明细。

## 知识档案

```json
{
  "student_id": "test-child-001",
  "known_vocabulary": ["I", "like", "apple", "school"],
  "grammar_whitelist": [
    { "name": "一般现在时", "rule": "可以使用一般现在时表达日常行为" },
    { "name": "第三人称单数", "rule": "he/she/it + 动词三单形式" }
  ]
}
```

- 只有家长侧接口能改；**模型没有任何写通道**；
- 首次运行写入种子档案，之后即使清空也不会自动重建（用版本号与文件存在性判断）。

## 测试

```bash
cd task4-ai
python -m pytest -q          # 36 项
python run_real_model.py     # 真实模型三主题 + 六个边界案例
```

测试用 `ELT_TASK4_PROFILE_PATH` 指向临时档案，正式 `data/profile.json` 不被污染。

- 测试报告（含真实模型记录、浏览器实测、未覆盖风险）：[`test-report.md`](test-report.md)
- 真实模型运行明细：[`real-model-runs/real-model-runs.json`](real-model-runs/real-model-runs.json)
- 界面截图：[`screenshots/`](screenshots/)

## 本关范围

只做「阅读材料生成 + 知识边界校验」，**不含**完整阅读学习页面、听力、口语、语音识别、
用户登录、小程序、云端部署。
