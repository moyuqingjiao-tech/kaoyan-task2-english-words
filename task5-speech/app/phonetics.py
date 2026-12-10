"""音素层工具：CMU 词典查询、音素编辑距离、最小对立对与纠音提示。

只做「用现成词典 + 字符串比对」的事，不训练任何声学模型。
"""
from __future__ import annotations

import functools
from dataclasses import dataclass

from .textutils import strip_stress

try:  # cmudict 包自带数据，不需要联网下载
    import cmudict

    _DICT = cmudict.dict()
except Exception:  # pragma: no cover - 缺依赖时降级为「无音标」
    _DICT = {}


@functools.lru_cache(maxsize=4096)
def phonemes(word: str) -> tuple[str, ...] | None:
    """取该词的第一种发音（去重音）。词典里没有就返回 None，不猜。"""
    entries = _DICT.get(word.lower())
    if not entries:
        return None
    return tuple(strip_stress(entries[0]))


def has_phonemes(word: str) -> bool:
    return phonemes(word) is not None


def _levenshtein(a: list[str], b: list[str]) -> int:
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def phoneme_similarity(a: list[str], b: list[str]) -> float:
    """归一到 [0,1] 的音素相似度。两边都没音标时返回 0.0（不猜）。"""
    if not a or not b:
        return 0.0
    return max(0.0, 1.0 - _levenshtein(a, b) / max(len(a), len(b)))


@dataclass(frozen=True)
class PhonemeDiff:
    index: int
    expected: str
    heard: str
    position: str  # 词首 / 词中 / 词尾


def minimal_pair_diff(expected_word: str, heard_word: str) -> PhonemeDiff | None:
    """只在「等长且只差一个音素」时才给出精确到音素的判断。

    这是刻意保守：差两个以上音素时无法确定到底错在哪，就不编。
    """
    a, b = phonemes(expected_word), phonemes(heard_word)
    if not a or not b or len(a) != len(b):
        return None
    diff = [i for i, (x, y) in enumerate(zip(a, b)) if x != y]
    if len(diff) != 1:
        return None
    i = diff[0]
    if i == 0:
        pos = "词首"
    elif i == len(a) - 1:
        pos = "词尾"
    else:
        pos = "词中"
    return PhonemeDiff(index=i, expected=a[i], heard=b[i], position=pos)


# 只对这张表里的「已知易混音」给具体口型建议；表外音素不硬解释。
_CONFUSION_HINTS: dict[tuple[str, str], str] = {
    ("TH", "S"): "/θ/ 读成了 /s/：舌尖要伸到上下齿之间轻送气，不要用牙齿挡成 /s/。",
    ("TH", "T"): "/θ/ 读成了 /t/：不要用舌尖顶住上齿龈爆破，改成齿间摩擦送气。",
    ("TH", "F"): "/θ/ 读成了 /f/：用舌尖而不是嘴唇，气要从舌齿之间出来。",
    ("DH", "D"): "/ð/ 读成了 /d/：舌尖轻触上齿，声带振动并送气摩擦。",
    ("DH", "Z"): "/ð/ 读成了 /z/：舌尖要伸到齿间，不是舌面靠近硬腭。",
    ("R", "L"): "/r/ 读成了 /l/：舌尖不要碰上齿龈，舌中部抬起、嘴唇略圆。",
    ("L", "R"): "/l/ 读成了 /r/：舌尖要真正碰上齿龈再放开。",
    ("V", "W"): "/v/ 读成了 /w/：上齿轻咬下唇摩擦，不要圆唇滑动。",
    ("W", "V"): "/w/ 读成了 /v/：双唇要先圆再打开，不要用牙齿碰唇。",
    ("S", "SH"): "/s/ 读成了 /ʃ/：舌位要平，不要卷向硬腭。",
    ("SH", "S"): "/ʃ/ 读成了 /s/：舌面要抬高靠近硬腭再送气。",
    ("F", "TH"): "/f/ 读成了 /θ/：用上齿咬下唇，不要把舌尖伸出来。",
    ("Z", "S"): "结尾 /z/ 丢了浊音：保持声带振动，别读成清音 /s/。",
    ("T", "D"): "词尾 /t/ 读成了 /d/：结尾要清音收尾，不要带声带振动。",
    ("K", "G"): "/k/ 读成了 /g/：结尾保持清音。",
    ("P", "B"): "/p/ 读成了 /b/：双唇爆破要清音，不带振动。",
    ("N", "NG"): "/n/ 与 /ŋ/ 混淆：/n/ 舌尖抵齿龈，/ŋ/ 舌根抵软腭。",
    ("NG", "N"): "/ŋ/ 与 /n/ 混淆：词尾 -ing 要发成鼻音 /ŋ/，舌尖不要前顶。",
}


def hint_for(expected: str, heard: str) -> str:
    return _CONFUSION_HINTS.get(
        (expected, heard),
        f"/{expected.lower()}/ 读成了 /{heard.lower()}/，建议单独慢速练习这一对音。",
    )


# 拼写层面的易混辅音（当识别结果的词不在 CMU 词典里时，只能退到字母层面比对）
_GRAPHEME_TO_PHONEME = {
    "v": "V", "w": "W", "r": "R", "l": "L", "s": "S", "t": "T",
    "f": "F", "th": "TH", "z": "Z", "d": "D", "n": "N", "p": "P", "b": "B", "k": "K", "g": "G",
}


def _position(idx: int, total: int) -> str:
    if idx == 0:
        return "词首"
    if idx == total - 1:
        return "词尾"
    return "词中"


def suspect_hint(expected_word: str, heard_word: str) -> dict | None:
    """在「不是严格最小对立对」时给出**疑似**提示，措辞必须带"疑似"。

    两种情况会走到这里：
    1. 两边都有音标但长度不同（thin → sink：TH IH N vs S IH NG K）
    2. 识别结果不在词典里（very 被识别成 WERI），只能退到首字母比对
    两种情况都拿不到"精确到第几个音素"的结论，所以 confidence 标 suspect，
    不允许在 UI 上当成确定结论展示。
    """
    a, b = phonemes(expected_word), phonemes(heard_word)
    if a and b:
        for i, (x, y) in enumerate(zip(a, b)):
            if x != y and (x, y) in _CONFUSION_HINTS:
                return {
                    "index": i, "expected": x, "heard": y,
                    "position": _position(i, len(a)),
                    "advice": _CONFUSION_HINTS[(x, y)],
                    "confidence": "suspect",
                    "basis": "音素序列对齐后首个已知易混音不同（两侧长度不一致，无法精确到唯一音素）",
                }
        return None

    # 退到拼写层面：只在首字母就不同、且属于已知易混对时才提示
    exp, heard = expected_word.lower(), heard_word.lower()
    if not heard or exp[:1] == heard[:1]:
        return None
    e0, h0 = exp[:1], heard[:1]
    e_ph, h_ph = _GRAPHEME_TO_PHONEME.get(e0), _GRAPHEME_TO_PHONEME.get(h0)
    if not e_ph or not h_ph or (e_ph, h_ph) not in _CONFUSION_HINTS:
        return None
    return {
        "index": 0, "expected": e_ph, "heard": h_ph, "position": "词首",
        "advice": _CONFUSION_HINTS[(e_ph, h_ph)],
        "confidence": "suspect",
        "basis": "识别结果不在 CMU 词典内，仅按拼写首字母与已知易混音对推断，可靠性较低",
    }


def describe_phoneme_table() -> dict:
    """对外声明音素能力的边界，供 API 如实回传。"""
    return {
        "source": "CMU Pronouncing Dictionary（cmudict，126052 词条，本地数据，未训练）",
        "phoneme_alphabet": "ARPAbet（去重音数字后比对）",
        "granularity": "partial",
        "explain": (
            "只有在识别结果与目标词构成「等长、仅差一个音素」的最小对立对时，"
            "才给出精确到音素的判断与纠音提示；差两个及以上音素时只说单词读错，不编造音素。"
        ),
        "hint_coverage": sorted({f"/{a.lower()}/→/{b.lower()}/" for a, b in _CONFUSION_HINTS}),
        "not_provided": [
            "逐音素的独立发音分数（需要声学模型，本 Provider 不做）",
            "语调 / 重音 / 韵律评分",
        ],
    }
