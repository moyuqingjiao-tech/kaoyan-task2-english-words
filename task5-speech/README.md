# task5-speech · 英语语音系统（TTS / ASR / 发音评测）

第五关独立模块：三项语音能力**分别接入、分别测试、分别报告**。
不改动 task1–task4 的任何代码。

> **本关最重要的一句话**：ASR 识别出文本 ≠ 发音评测。
> 识别文本只说明"系统听成了什么"，发音评分说明"读得怎么样"。
> 本模块把两者做成两次独立调用、两个独立端点、两个独立面板，代码里没有任何一处
> 拿 ASR 文本去冒充发音分数。

---

## 一、三项能力用了什么服务

| 能力 | Provider | 是否需密钥 | 是否真实第三方服务 | 关键能力 |
|---|---|---|---|---|
| TTS | `edge`（微软 Edge 在线朗读通道，`edge-tts`） | 否 | 是 | 47 个英语声音、en-US/en-GB、语速 ±% |
| ASR | `whisper`（faster-whisper `base.en`，本地 CPU） | 否 | 否（本地开源模型，非云端服务） | 词级时间戳、逐词置信度 |
| 发音评测 | `local_rule`（自建可解释评分 + CMU 词典音素比对） | 否 | **否（自建）** | 总分/准确度/流利度/完整度/逐词/部分音素 |
| 发音评测（备选） | `iflytek`（讯飞 ISE）/ `tencent`（智聆口语评测） | 是 | 是 | 真音素级 |
| TTS（备份） | `google`（Google 翻译 TTS） | 否 | 是 | 单声音、无语速控制 |

**为什么发音评测默认是自建**：能给出真音素级评分的三家（讯飞 ISE、腾讯云智聆、Azure）
都要注册+实名，Azure 还要外币卡。本关按"先报成本再决定"的规矩没有购买任何 API，
所以默认走自建，并把付费 Provider 的接入口留好（填密钥即切）。

**自建 Provider 的能力边界写死在代码里**（`app/providers/pronunciation.py` → `capabilities()`），
不是只写在文档里：

- 提供：总分、准确度、流利度、完整度、逐词状态与分数、漏读/多读定位
- 部分提供：音素级 —— 仅在"识别结果与目标词构成最小对立对"时精确到某个音素；
  只拿到"疑似"结论时，总分封顶 85 并要求人工复核
- 不提供：逐音素独立分数、语调/重音/韵律评分
- 拒绝给高分的情形：未识别到语音、信噪比过低、识别置信度过低、大段漏读

服务调研、成本、免费额度与限制见 [`reference/service-survey.md`](reference/service-survey.md)。

---

## 二、目录

```
task5-speech/
├── app/
│   ├── providers/            # 三类 Provider 抽象与实现（换服务商只改环境变量）
│   │   ├── base.py           # TTSProvider / ASRProvider / PronunciationProvider
│   │   ├── tts.py            # edge（主）/ google（备份）/ mock（仅测试）
│   │   ├── asr.py            # whisper（主）/ mock（仅测试）
│   │   └── pronunciation.py  # local_rule（自建）/ iflytek、tencent（接口留好）
│   ├── routers/speech.py     # /api/tts /asr /pronunciation /practice /records
│   ├── audio.py              # 魔数嗅探、解码、时长与体积限制、信噪比粗估
│   ├── textutils.py          # 归一化（含数字→英文，防 three 被识别成 3 时误判）
│   ├── phonetics.py          # CMU 词典、最小对立对、纠音提示、疑似提示
│   ├── scoring.py            # 评分计算（纯函数，可单测）
│   ├── schemas.py            # Pydantic 模型
│   ├── config.py             # 环境变量配置
│   └── main.py               # FastAPI 入口
├── frontend/index.html       # 跟读页面：播放 → 录音/上传 → 双结果展示 → 重录
├── tests/                    # 98 项快速测试 + 2 项真实服务集成测试
├── tools/
│   ├── make_fixtures.py      # 生成测试夹具（整句合成，只改一个词）
│   ├── run_real_tests.py     # 三项能力的真实调用测试，结果落盘
│   ├── make_calibration_report.py  # 生成阈值标定说明
│   ├── browser_shots.py      # CDP 驱动无头 Chrome 走完流程并截图
│   ├── smoke_check.py        # 端到端冒烟
│   └── probe_edge_tts.py / probe_asr.py  # 选型阶段的服务探测
├── samples/fixtures/         # 合成夹具 wav + manifest（synthetic=true）
├── recordings/               # 用户上传/录制的音频（不进 Git）
├── reports/                  # 真实调用原始结果、标定数据、练习记录
├── screenshots/              # 浏览器实测截图 A–I
├── reference/service-survey.md
├── README.md / test-report.md
├── requirements.txt / .env.example / .gitignore / pytest.ini
```

---

## 三、跑起来

```bash
cd task5-speech
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt     # Windows
# source .venv/bin/activate && pip install -r requirements.txt  # macOS/Linux

cp .env.example .env      # 不改也能跑：默认全免密钥
.venv/Scripts/python -m uvicorn app.main:app --host 127.0.0.1 --port 8005
# 打开 http://127.0.0.1:8005/
```

首次调用 ASR 会自动下载 `base.en` 权重（约 145MB，缓存在 `models/`，已 gitignore）。

切换服务商只改 `.env`：

```ini
T5_TTS_PROVIDER=edge|google|mock
T5_ASR_PROVIDER=whisper|mock
T5_PRONUNCIATION_PROVIDER=local_rule|iflytek|tencent
```

---

## 四、API

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/health` | 三项能力各自的 `capabilities()`（含"提供/不提供/是否已验证"） |
| GET | `/api/tts/voices` | 英语声音列表（47 个，14 个地区） |
| POST | `/api/tts` | `{text, voice, rate}` → 音频文件 + 服务商/声音/语速/格式/字符数/延迟 |
| GET | `/api/tts/audio/{file}` | 播放生成的音频（限制在 samples 目录内，防路径穿越） |
| POST | `/api/asr` | 上传音频（multipart）→ 识别文本 + 词级时间戳 + 置信度 + 音频元信息 |
| POST | `/api/pronunciation` | 上传音频 + `target_text` → 发音评分（独立调用） |
| POST | `/api/practice` | 跟读流程：ASR 与评测**各自独立调用**，分别返回，保存练习记录 |
| GET | `/api/records` | 最近练习记录 |

错误响应统一为 `{"error": {code, capability, provider, message, hint}}`，
`capability` 明确告诉前端是 tts / asr / pronunciation / practice 哪一项失败。

---

## 五、隐私与数据

| 项 | 处理方式 |
|---|---|
| 测试录音 | 全部为**合成音**（`samples/fixtures/*.wav`，manifest 里 `synthetic: true`）；真人录音待补，补齐后放 `recordings/inbox/`，不进 Git |
| 用户录音保存位置 | `recordings/`（`practice-*.wav`），随练习记录写入 `reports/practice-records.jsonl` |
| 删除方式 | 直接删除 `recordings/` 与 `reports/practice-records.jsonl`；页面「重来」只清当前会话 |
| API Key | 只从 `.env` 读，`.env` 在 `.gitignore`；代码/测试/报告里没有任何真实密钥 |
| 音频是否发给第三方 | TTS：只发**文本**给微软（不发音频）；ASR：whisper **完全本地**，音频不出机器；若切到讯飞/腾讯云，音频会上传，需另行评估 |
| 服务商数据保留政策 | edge-tts 走 Edge 朗读通道，其日志与保留策略**未核实**；faster-whisper 本地无上传；讯飞/腾讯云的音频保留政策**未核实**（未开通账号，无法核对条款） |
| 儿童数据 | 本关只用成人/合成音频，不采集儿童语音，不用于训练 |

---

## 六、必须知道的限制（不允许在汇报里隐瞒）

1. **发音评分是自建的，不是考试级音素评分。** 准确度来自"词是否被正确识别 + 音素相似度"，
   不是声学模型逐音素打分。要那种分数必须接讯飞/腾讯云/Azure。
2. **口音会被扣分。** 合成印度口音把 `thin` 读得接近 `ten`，ASR 记成 `10`，系统判为
   "疑似读错"并把可靠性降到 medium（总分封顶 85）。这是本方案的已知短板。
3. **测试夹具是合成音，不是真人录音。** 任务书要求的"成人真人录音（含口音与噪声场景）"
   尚未完成，`recordings/` 目前为空，报告里标为未完成项。
4. **ASR 依赖 whisper `base.en`**，重口音、嘈杂环境的准确率明显低于商用大模型；
   切换 `T5_WHISPER_MODEL=small.en/medium.en` 可以更好，但速度更慢。
5. **讯飞 / 腾讯云 Provider 只是接口脚手架**，`capabilities().verified = false`，
   有密钥也会明确拒绝调用（不会返回编造分数），需要先做一次真实联调。
6. **edge-tts 不是官方 SLA 服务**，微软可能变更通道；已内置 3 次重试 + Google 备份通道。

---

## 七、复现真实测试

```bash
.venv/Scripts/python tools/make_fixtures.py            # 生成 16 个合成夹具（需联网调 TTS）
.venv/Scripts/python tools/run_real_tests.py           # 25 次 TTS + 6 场景 ASR + 14 例评测
.venv/Scripts/python tools/make_calibration_report.py  # 生成 reports/calibration.md
.venv/Scripts/python -m pytest                         # 98 项快速测试
.venv/Scripts/python -m pytest -m slow                 # 2 项真实服务集成测试
.venv/Scripts/python tools/browser_shots.py            # 浏览器 A–I 截图（需服务在 8005 运行）
```

结果与证据：

- `reports/real-runs.json`：三项能力的完整原始结果（含逐词、音素、时间戳）
- `reports/calibration.md`：分数曲线的标定依据与分离度
- `screenshots/`：A–I 九张浏览器实测截图
- `test-report.md`：逐项对照任务书 A–I 通过标准的说明

---

## 八、第三方文档

- edge-tts：<https://github.com/rany2/edge-tts>
- faster-whisper：<https://github.com/SYSTRAN/faster-whisper>
- Whisper 模型：<https://huggingface.co/Systran/faster-whisper-base.en>
- CMU Pronouncing Dictionary：<https://github.com/cmusphinx/cmudict>
- 科大讯飞语音评测（备选）：<https://www.xfyun.cn/doc/Ise/IseAPI.html>
- 腾讯云智聆口语评测（备选）：<https://cloud.tencent.com/document/product/884>
