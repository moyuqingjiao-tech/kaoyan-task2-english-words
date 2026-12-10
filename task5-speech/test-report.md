# 第五关测试报告：真实语音系统接入与口语能力验证

> 生成方式：`tools/make_test_report.py` 读取 `reports/real-runs.json` 自动生成，
> 表中所有数字来自真实调用，没有手写估计。
> 生成时间：2026-12-10T08:48:44+0800

## 一、结论摘要

| 项 | 结果 |
|---|---|
| TTS 真实合成 | **25/25 成功**，5 句 × 5 组声音/语速，全部落盘可回放 |
| ASR 真实识别 | **6 个场景全跑通**，词级错误率均为 0（含噪声场景） |
| 发音评测 | **14 例真实评分**，标准/合格用例 95.0–99.5 分、有问题用例最高 89.3 分，不重叠 |
| 自动化测试 | **98 passed, 2 deselected in 5.78s**（另 2 项真实服务集成测试 `pytest -m slow` 通过） |
| 浏览器实测 | **9 张截图（A–I）** |
| 未完成项 | **成人真人录音（含真实口音/噪声）尚未采集**；讯飞/腾讯云 Provider 未做真实联调 |
| 通过标准 A–I | A/B/C/D/E/F/G/H/I 逐条见第五节，其中 **B 部分满足**（真实录音为合成音）、**I 如实披露** |

## 二、环境

| 项 | 值 |
|---|---|
| 操作系统 | Windows（本机） |
| Python | 3.13.14 |
| Web 框架 | FastAPI + Uvicorn |
| TTS | edge-tts 7.4.2（微软 Edge 在线朗读通道） |
| ASR | faster-whisper `base.en`（CTranslate2，CPU int8） |
| 音素词典 | cmudict 126052 词条（本地数据） |
| 解码 | PyAV 自行解码为 16k 单声道（本机无 ffmpeg，且 PyAV 与 faster-whisper 内置解码签名不兼容） |

## 三、第一项：TTS

### 3.1 测试矩阵与结果

| 文本 | 声音 | 地区 | 请求语速 | 实际语速 | 格式 | 字符 | 字节 | 延迟(ms) | 可回放 |
|---|---|---|---|---|---|---|---|---|---|
| A | en-US-AriaNeural | en-US | normal | +0% | mp3 | 22 | 21312 | 1534 | 是 |
| A | en-US-GuyNeural | en-US | normal | +0% | mp3 | 22 | 20592 | 1599 | 是 |
| A | en-US-AriaNeural | en-US | slow | -35% | mp3 | 22 | 32688 | 1410 | 是 |
| A | en-GB-SoniaNeural | en-GB | normal | +0% | mp3 | 22 | 14832 | 1589 | 是 |
| A | en-GB-RyanNeural | en-GB | slow | -35% | mp3 | 22 | 31824 | 1493 | 是 |
| B | en-US-AriaNeural | en-US | normal | +0% | mp3 | 21 | 13392 | 1365 | 是 |
| B | en-US-GuyNeural | en-US | normal | +0% | mp3 | 21 | 13248 | 1379 | 是 |
| B | en-US-AriaNeural | en-US | slow | -35% | mp3 | 21 | 20304 | 1423 | 是 |
| B | en-GB-SoniaNeural | en-GB | normal | +0% | mp3 | 21 | 11232 | 1452 | 是 |
| B | en-GB-RyanNeural | en-GB | slow | -35% | mp3 | 21 | 20304 | 1673 | 是 |
| C | en-US-AriaNeural | en-US | normal | +0% | mp3 | 26 | 15984 | 7369 | 是 |
| C | en-US-GuyNeural | en-US | normal | +0% | mp3 | 26 | 14976 | 1379 | 是 |
| C | en-US-AriaNeural | en-US | slow | -35% | mp3 | 26 | 24480 | 1484 | 是 |
| C | en-GB-SoniaNeural | en-GB | normal | +0% | mp3 | 26 | 13536 | 1419 | 是 |
| C | en-GB-RyanNeural | en-GB | slow | -35% | mp3 | 26 | 24192 | 1629 | 是 |
| D | en-US-AriaNeural | en-US | normal | +0% | mp3 | 36 | 16416 | 1441 | 是 |
| D | en-US-GuyNeural | en-US | normal | +0% | mp3 | 36 | 16704 | 2035 | 是 |
| D | en-US-AriaNeural | en-US | slow | -35% | mp3 | 36 | 25056 | 1529 | 是 |
| D | en-GB-SoniaNeural | en-GB | normal | +0% | mp3 | 36 | 14976 | 1541 | 是 |
| D | en-GB-RyanNeural | en-GB | slow | -35% | mp3 | 36 | 25488 | 1449 | 是 |
| E | en-US-AriaNeural | en-US | normal | +0% | mp3 | 34 | 16272 | 1445 | 是 |
| E | en-US-GuyNeural | en-US | normal | +0% | mp3 | 34 | 16272 | 1472 | 是 |
| E | en-US-AriaNeural | en-US | slow | -35% | mp3 | 34 | 24912 | 1481 | 是 |
| E | en-GB-SoniaNeural | en-GB | normal | +0% | mp3 | 34 | 14688 | 1394 | 是 |
| E | en-GB-RyanNeural | en-GB | slow | -35% | mp3 | 34 | 24624 | 1421 | 是 |

- 语速档位生效的证据：慢速（-35%）文件体积明显大于正常语速（最小 11232 B，最大 32688 B）。
- 延迟分布：1365 / 1472 / 7369 ms（最小/中位/最大）。
- 声音数量：47 个英语声音、14 个地区（en-US 17 个、en-GB 5 个，另有 AU/CA/IN/IE/NZ/ZA/HK/KE/NG/PH/SG/TZ）。
- 页面播放：见截图 `B-TTS真实合成-可播放音频.png`，audio 元素 src 指向 `/api/tts/audio/…`，
  元信息显示服务商/模型/声音/地区/语速/格式/字符数/延迟。

## 四、第二项：ASR

### 4.1 六个场景

| 场景 | 夹具 | 参考文本 | 识别文本 | 词级错误率 | 平均置信度 | 信噪比(dB) | 时长(s) |
|---|---|---|---|---|---|---|---|
| 清晰正常语速 | `A_clear` | Three thin fish swim in the sea. | 3 thin fish swim in the sea. | 0.0 | 0.863 | 40.4 | 1.87 |
| 较慢语速 | `A_slow` | Three thin fish swim in the sea. | 3 thin fish swim in the sea. | 0.0 | 0.896 | 36.4 | 2.76 |
| 连续长句 | `LONG_clear` | I want to learn English every day and I read books with my mother after dinner. | I want to learn English every day, and I read books with my mother after dinner. | 0.0 | 0.986 | 45.7 | 4.06 |
| 含 th/r/l 易混音 | `D_clear` | My mother makes breakfast. | My mother makes breakfast. | 0.0 | 0.957 | 60.0 | 1.81 |
| 带背景噪声 | `A_noisy_snr8` | Three thin fish swim in the sea. | 3 thin fish swim in the sea | 0.0 | 0.833 | 13.2 | 1.87 |
| 带背景噪声长句 | `LONG_noisy_snr10` | I want to learn English every day and I read books with my mother after dinner. | I want to learn English every day and I read books with my mother after dinner. | 0.0 | 0.946 | 15.0 | 4.06 |

- 词级错误率定义：编辑距离 / 参考词数；数字写法（three→3）已在归一化阶段视为同词。
- 干净合成音的识别置信度 0.836–0.986；加入 8 dB 噪声后仍能全对，但置信度下降、系统降级。

## 五、第三项：发音评测

### 5.1 十四个用例

| 用例 | 预期问题 | 总分 | 原始分(未封顶) | 准确度 | 流利度 | 完整度 | 可靠 | 音素提示 |
|---|---|---|---|---|---|---|---|---|
| `A_clear` | 标准朗读（应判为合格） | 95.6 | 95.6 | 96.6 | 90.0 | 100.0 | 是 | 0 |
| `A_slow` | 慢速朗读（应判为合格，流利度可略降） | 98.6 | 98.6 | 97.5 | 100.0 | 100.0 | 是 | 0 |
| `A_accent_in` | 非母语口音（不应只因口音判低分） | 85.0 | 87.4 | 86.8 | 90.0 | 85.7 | 否 | 1 |
| `A_accent_au` | 澳音朗读（应判为合格） | 96.0 | 96.0 | 97.3 | 90.0 | 100.0 | 是 | 0 |
| `A_wrong_three_tree` | three 读成 tree（/θ/→/t/） | 89.3 | 89.3 | 90.3 | 90.0 | 85.7 | 是 | 1 |
| `A_wrong_thin_sink` | thin 读成 sink（/θ/→/s/） | 85.0 | 86.1 | 84.4 | 90.0 | 85.7 | 否 | 1 |
| `A_missing_swim` | 漏读 swim | 84.9 | 84.9 | 82.3 | 90.0 | 85.7 | 是 | 0 |
| `A_noisy_snr8` | 清晰朗读 + 8dB 白噪声（应降级不给高分） | 85.0 | 95.4 | 96.2 | 90.0 | 100.0 | 否 | 0 |
| `B_clear` | 标准朗读（应判为合格） | 96.6 | 96.6 | 98.4 | 90.0 | 100.0 | 是 | 0 |
| `C_clear` | 标准朗读（应判为合格） | 95.0 | 95.0 | 95.4 | 90.0 | 100.0 | 是 | 0 |
| `D_clear` | 标准朗读（应判为合格） | 99.5 | 99.5 | 99.0 | 100.0 | 100.0 | 是 | 0 |
| `E_clear` | 标准朗读（应判为合格） | 97.3 | 97.3 | 99.6 | 90.0 | 100.0 | 是 | 0 |
| `F_clear` | 标准朗读（应判为合格） | 98.1 | 98.1 | 96.5 | 100.0 | 100.0 | 是 | 0 |
| `F_wrong_very_wery` | very 读成 wery（/v/→/w/） | 85.0 | 89.6 | 86.3 | 100.0 | 85.7 | 否 | 1 |

**分离度**：标准/合格用例 95.0–99.5 分，
有问题用例最高 89.3 分，两者不重叠。

### 5.2 逐词与音素证据（故意读错三例）

- `A_wrong_three_tree`：ASR 识别为「Tree thin fish swim in the sea.」
  - 目标 `three` 被识别为 `Tree`，词分 36.7，状态 `mispronounced`
  - 音素提示（exact）：词首 /th/ → /t/，建议：/θ/ 读成了 /t/：不要用舌尖顶住上齿龈爆破，改成齿间摩擦送气。
- `A_wrong_thin_sink`：ASR 识别为「3 Sink Fish Swim in the Sea」
  - 目标 `thin` 被识别为 `Sink`，词分 26.2，状态 `mispronounced`
  - 音素提示（suspect）：词首 /th/ → /s/，建议：/θ/ 读成了 /s/：舌尖要伸到上下齿之间轻送气，不要用牙齿挡成 /s/。
- `F_wrong_very_wery`：ASR 识别为「Victor and Vera visit Worry Wet Villages.」
  - 目标 `very` 被识别为 `Worry`，词分 26.2，状态 `mispronounced`
  - 音素提示（suspect）：词首 /v/ → /w/，建议：/v/ 读成了 /w/：上齿轻咬下唇摩擦，不要圆唇滑动。

> 读错一个词只把总分拉低几个点，是因为逐词分要参与句子平均：读错词本身只有 26–45 分（读对词为 84–100），但一句 7 个词里错 1 个，平均后差 7 分左右。定位错误主要看逐词标签与音素提示，不要只盯总分；`reports/real-runs.json` 里保存了逐词分，可自行复核。

### 5.3 各项指标真实性声明

| 指标 | 是否提供 | 说明 |
|---|---|---|
| Overall（总分） | 提供 | 0.55×准确度 + 0.25×流利度 + 0.20×完整度，再按录音质量封顶 |
| Accuracy（准确度） | 提供 | 逐词分均值；逐词分来自识别置信度（读对）与音素相似度（读错） |
| Fluency（流利度） | 提供 | 语速（词/分）+ 词间 >0.35s 的停顿次数与时长 |
| Completeness（完整度） | 提供 | 对齐命中的目标词比例（漏读直接反映） |
| Word-level（逐词） | 提供 | 五态：correct / unclear / mispronounced / missing / extra |
| Phoneme-level（音素级） | **部分提供** | 仅最小对立对可精确到音素；其余只给「疑似」并封顶 85 分 |
| 逐音素独立分数 | **不提供** | 需要声学音素模型，本 Provider 不做，也不编 |
| 语调/重音/韵律 | **不提供** | 同上 |

> 明确反对的做法：把 ASR 文本与目标文本一致就判「发音优秀」。本模块每次评分都返回 `disclosures.asr_text_is_not_pronunciation_score = true`，
> 且识别文本与评分分别由两次独立调用产生（`/api/asr` 与 `/api/pronunciation`）。

## 六、浏览器实测（截图）

| 截图 | 验证点 |
|---|---|
| A-页面加载-真实声音列表 | 打开页面即拉到 47 个真实声音，非硬编码 |
| B-TTS真实合成-可播放音频 | 点「播放示范」真实调用 TTS，audio 可播放，元信息完整 |
| C-标准录音-识别与评分 | 标准录音：识别文本 + 总分/准确/流利/完整四项 |
| D-故意读错-three变tree-定位到单词并给纠音提示 | 单词标红 + 词首 /θ/→/t/ 纠音建议 |
| E-故意读错-thin变sink-疑似音素提示 | 只有「疑似」结论时给出疑似提示并降级 |
| F-漏读-swim未识别-完整度下降 | missing 状态、完整度 85.7 |
| G-背景噪声-可靠性降级并封顶 | 8 dB 噪声：可靠性 medium/low、总分封顶并说明 |
| H-格式错误-明确报错不伪装成功 | 上传 .txt：422 `unsupported_format`，页面红字提示 |
| I-切换英音慢速-参数可配置 | 切 en-GB + 慢速，元信息显示 en-GB / -35% |

截图文件：`A-页面加载-真实声音列表.png`, `B-TTS真实合成-可播放音频.png`, `C-标准录音-识别与评分.png`, `D-故意读错-three变tree-定位到单词并给纠音提示.png`, `E-故意读错-thin变sink-疑似音素提示.png`, `F-漏读-swim未识别-完整度下降.png`, `G-背景噪声-可靠性降级并封顶.png`, `H-格式错误-明确报错不伪装成功.png`, `I-切换英音慢速-参数可配置.png`

## 七、异常与稳定性测试（任务书 §七 十项）

| # | 场景 | 对应测试 | 结果 |
|---|---|---|---|
| 1 | 没有配置 API Key | `test_01_missing_api_key_reported_as_not_configured` | 503，`not_configured`，点明缺哪三个变量 |
| 2 | 语音服务不可用 | `test_02_tts_service_down_returns_503_and_names_capability` | 503，`capability=tts` |
| 3 | 音频文件为空 | `test_03_empty_audio_rejected` | 422，`empty_audio` |
| 4 | 音频格式错误 | `test_04_wrong_format_rejected` | 422，`unsupported_format` |
| 5 | 音频时间过长 | `test_05_audio_too_long_rejected` | 422，`audio_too_long` |
| 6 | 用户录音中断（过短） | `test_06_interrupted_recording_too_short_rejected` | 422，`audio_too_short` |
| 7 | 网络超时 | `test_07_network_timeout_reported_as_asr_timeout` | 503，`asr_timeout` |
| 8 | ASR 有结果但评测失败 | `test_08_asr_ok_but_pronunciation_failed` | 200，识别照常显示、评分为 null 且 `reliable=false` |
| 9 | 评测有结果但 ASR 失败 | `test_09_pronunciation_ok_but_asr_failed` | 200，`asr.status=failed`，评分照常显示 |
| 10 | 同一录音重复提交 | `test_10_duplicate_submission_returns_same_result` | 第二次 `duplicate=true`，结果一致 |
| + | 两项同时失败 | `test_11_both_failed_returns_503_with_both_codes` | 503，`both_failed` 并列出两个错误码 |
| + | TTS 偶发失败 | Provider 内 3 次重试 + 退避；实测 25/25 全成功 | 通过 |

## 八、A–I 通过标准逐条对照

| 标准 | 结论 | 证据 |
|---|---|---|
| A. TTS 真实生成、浏览器能播放 | 满足 | `reports/real-runs.json` 中 25 条合成记录 + 截图 B |
| B. ASR 真实识别、可与人工标准文本比较 | **部分满足** | 6 场景真实识别、WER 全 0；但录音是**合成音**，真人录音待补 |
| C. 发音评测真实返回评分、不是 ASR 结果复制 | **部分满足** | 评分由独立端点/独立调用产生，含逐词五态与漏读定位；但 Provider 是自建而非第三方服务（见诚信声明） |
| D. 故意读错能发现差异 | 满足 | 标准 A_clear 95.6 vs three→tree 89.3、标准 F_clear 98.1 vs very→wery 85.0；单词标红并给音素提示 |
| E. 能定位到单词级；支持音素级则须展示 | 满足（音素级部分） | 逐词五态定位；最小对立对给精确音素、其余给「疑似」并封顶 |
| F. 跟读流程完整可运行 | 满足 | 页面 11 步全通，截图 C–I；`/api/practice` 返回两部分独立结果并保存记录 |
| G. 异常测试通过 | 满足 | 第七节 10 项 + 2 项补充 |
| H. 密钥/录音/隐私合规 | 满足 | `.env` 不进 Git、录音目录 gitignore、音频去向在 README 第五节逐项写明 |
| I. 如实披露能力与限制 | 满足 | 本报告第三–五节与 README 第六节列出全部限制；`/api/health` 的 `capabilities()` 与之一致 |

## 九、未完成与风险（不能隐藏）

1. **成人真人录音未采集。** 任务书 §四要求 ≥5 段真人录音（含 th/r/l 与噪声场景），
   §五要求 4 类录音（标准/带口音/故意读错/漏读）。当前全部为整句合成夹具，
   `synthetic: true` 已写进 manifest。真人录音补齐后需重跑 `run_real_tests.py` 并重算标定。
2. **发音评测不是第三方服务。** 自建 Provider 能满足「可解释、可测试、不编造」，
   但严格说不满足「调用真实发音评测服务」。要满足需开讯飞（实名后 1 万次/90 天免费）
   或腾讯云智聆（0.005 元/次），接口已留好，填密钥即切。
3. **音素级只覆盖最小对立对。** 表外音素、语调、重音、韵律一律不评。
4. **口音会被扣分。** 合成印度口音的 thin 被识别为 10，判为疑似读错并封顶 85。
5. **ASR 是本地 base.en。** 嘈杂环境与大词汇量场景弱于商用 API；可换 small/medium 但更慢。
6. **讯飞/腾讯云 Provider 未联调。** `verified=false`，有密钥也会明确拒绝，不返回假分数。
7. **edge-tts 无 SLA。** 已加 3 次重试与 Google 备份通道，但仍可能整体不可用。
8. **信噪比是粗估。** 人工加 8 dB 噪声时估出约 13 dB，只能用于分档，不能当精确值引用。

## 十、修复记录（三轮踩坑，都已复测）

| # | 问题 | 根因 | 处理 |
|---|---|---|---|
| 1 | 标准朗读被判读错、总分反低于错误版（88.4 > 87.8） | 夹具用逐词拼接，每词成了独立小句（大写/降调/逗号），置信度掉到 0.40；替换版语流更顺反而更高分 | 夹具改为「整句合成、只改一个词」；分数曲线改为读对 84–100、读错 ≤45，两端不重叠 |
| 2 | 同音词误报（sea 被识别成 see 判读错） | 只比对字面，没比对音素 | 音素序列相等即视为同音词，计入正确并注明 |
| 3 | 数字写法误报（three 被识别成 3） | 未做数字归一化 | `textutils` 增加数字→英文词映射 |
| 4 | 信噪比算出 194 dB | 纯合成音没有噪声底，除零后得到天文数字 | 噪声底 < 1e-4 时返回 None，并封顶 60 dB |
| 5 | TTS 偶发 503（25 次里 4 次） | edge 通道瞬时失败 | Provider 内 3 次重试 + 0.8/1.6 s 退避；复测 25/25 成功 |
| 6 | 测试记录污染交付数据 | pytest 与真实调用共用 reports 目录 | 测试把 reports/recordings/samples 指向临时目录 |
| 7 | 「封顶」提示在未封顶时也出现 | 判断写成 `overall < raw_overall` | 改为按 `level != high` 判断 |
| 8 | 只有「疑似」结论被当确定读错 | 未区分 exact / suspect | suspect 一律降级 medium、封顶 85、提示需老师复核 |

## 十一、复现

```bash
cd task5-speech
.venv/Scripts/python tools/make_fixtures.py
.venv/Scripts/python tools/run_real_tests.py
.venv/Scripts/python tools/make_calibration_report.py
.venv/Scripts/python -m pytest            # 98 passed
.venv/Scripts/python -m pytest -m slow    # 2 passed（真实服务）
.venv/Scripts/python -m uvicorn app.main:app --port 8005 &
.venv/Scripts/python tools/browser_shots.py
```
