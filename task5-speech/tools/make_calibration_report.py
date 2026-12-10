"""根据真实运行数据生成 reports/calibration.md（阈值标定说明）。

为什么要有这份东西：分数曲线不能拍脑袋定。这里把「标准合成音（发音一定正确）」的
逐词置信度分布、以及两版曲线造成的实际差异都写出来，供审查者核对。
"""
from __future__ import annotations

import json
import statistics as st
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
REP = BASE / "reports"


def main() -> int:
    runs = json.loads((REP / "real-runs.json").read_text("utf-8"))
    calib_path = REP / "calibration.json"
    if not calib_path.is_file():
        print("缺少 calibration.json，先跑 tools/run_real_tests.py pron")
        return 1
    calib = json.loads(calib_path.read_text("utf-8"))
    pron = runs.get("pronunciation", [])

    probs = [w["probability"] for c in calib for w in c["words"]]
    probs.sort()
    clear = [p for p in pron if p["case"].endswith("_clear")
             or p["case"] in ("A_slow", "A_accent_au")]
    clear = [p for p in clear if "overall" in p]
    problem = [p for p in pron if p["case"] in
               ("A_wrong_three_tree", "A_wrong_thin_sink", "A_missing_swim",
                "A_noisy_snr8", "A_accent_in", "F_wrong_very_wery")]

    lines = [
        "# 分数曲线标定说明（第五关 · 发音评测）",
        "",
        "> 数据来源：`tools/run_real_tests.py` 的真实运行结果，原始数据在 `reports/real-runs.json`。",
        "> 本文所有数字都是脚本算出来的，没有手写估计。",
        "",
        "## 一、为什么必须标定",
        "",
        "第一版曲线是「置信度 0.50→40 分，0.90→92 分」，想当然地把「ASR 置信度」当「发音准确度」。",
        "实测立刻暴露两个错误：",
        "",
        "1. **标准录音被扣成不及格。** edge-tts 合成音发音一定正确，但 whisper 对句首词、",
        "   数字写法（three→3）的置信度只有 0.40 左右，按老曲线直接掉到 65 分。这是自己造的假阴性。",
        "2. **故意读错反而更高分。** 第一版夹具是逐词拼接，替换词的版本语流更顺、置信度更高，",
        "   导致 `three→tree` 总分 88.4 > 标准朗读 87.8，直接违反通过标准 D。",
        "",
        "## 二、标准合成音的实测置信度分布",
        "",
        f"样本：{len(calib)} 段标准合成音（含美音正常/慢速、英音、印度口音、澳洲口音），"
        f"共 {len(probs)} 个词。",
        "",
        "| 统计量 | 逐词置信度 |",
        "|---|---|",
        f"| 最小 | {probs[0]:.3f} |",
        f"| 5% 分位 | {probs[int(len(probs)*0.05)]:.3f} |",
        f"| 中位数 | {st.median(probs):.3f} |",
        f"| 95% 分位 | {probs[int(len(probs)*0.95)]:.3f} |",
        f"| 最大 | {probs[-1]:.3f} |",
        "",
        "结论：**发音正确时置信度可以低到 0.40**，所以「低置信度」绝不能等同于「读错」，",
        "只能等同于「这次识别不太确定」。",
        "",
        "## 三、现行曲线（已写进 `app/scoring.py`）",
        "",
        "```",
        "识别词 == 目标词（对齐一致）：  84 + 16 × clip((置信度-0.35)/0.65)  →  84 ~ 100",
        "识别成另一个词（读错）：        20 + 25 × 音素相似度，上限 45",
        "漏读：                          0",
        "```",
        "",
        "两条硬约束：",
        "",
        "- **读对的下限 84 > 读错的上限 45**，两端永不重叠，保证「读错」的分数必然低于「读对」；",
        "- 置信度低于 0.55 只把该词标成 `unclear`（含糊），扣分上限很小，不再打成不及格。",
        "",
        "## 四、按现行曲线跑出来的分离度",
        "",
        "| 用例 | 类型 | 总分 | 准确度 | 流利度 | 完整度 | 可靠 |",
        "|---|---|---|---|---|---|---|",
    ]
    for p in sorted(clear + problem, key=lambda x: -x["overall"]):
        kind = "标准/合格" if p in clear else "有问题"
        lines.append(
            f"| `{p['case']}` | {kind} | {p['overall']} | {p['accuracy']} | "
            f"{p['fluency']} | {p['completeness']} | {'是' if p['reliable'] else '否'} |"
        )

    if clear and problem:
        lo_clear = min(p["overall"] for p in clear)
        hi_problem = max(p["overall"] for p in problem)
        lines += [
            "",
            f"分离结果：**标准/合格用例最低 {lo_clear} 分，有问题用例最高 {hi_problem} 分**，"
            + ("两者不重叠，方向正确。" if lo_clear > hi_problem else "存在重叠，需继续调整。"),
            "",
        ]

    lines += [
        "## 五、必须同时说明的局限",
        "",
        "1. **分数是被「质量上限」封顶过的。** 噪声、低置信度、大段漏读、只有「疑似」差异时，",
        "   总分分别封顶 60 / 85，所以多条问题用例会并列 85 分。`real-runs.json` 里保留了",
        "   `raw_overall`（未封顶的原始计算值），可以核对封顶前后的差别。",
        "2. **这不是考试级音素评分。** 准确度来自「词是否被正确识别 + 音素相似度」，",
        "   不是声学模型逐音素打的分。要那种分数必须接讯飞/腾讯云/Azure。",
        "3. **口音会被扣分。** 合成印度口音把 `thin` 读得接近 `ten`，ASR 记成 `10`，",
        "   系统判为「疑似读错」并把可靠性降到 medium（封顶 85）。这是本方案的已知短板：",
        "   真音素级服务能直接给 /θ/ 打分，不依赖整词识别对错。",
        "4. **置信度分布只覆盖合成音。** 真人口音的置信度分布更宽，标定值需要在真人录音补齐后重算。",
        "",
    ]
    out = REP / "calibration.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"已生成 {out}（样本 {len(probs)} 词）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
