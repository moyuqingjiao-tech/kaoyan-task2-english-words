"""文本归一化：把目标句和识别结果都压成可比对的词序列。"""
from __future__ import annotations

import re

_PUNCT = re.compile(r"[^a-z0-9' ]+")
_SPACE = re.compile(r"\s+")

# whisper 常把数字读成阿拉伯数字（"three" → "3"），不归一化会被误判成读错
_NUMBER_WORDS = {
    "0": "zero", "1": "one", "2": "two", "3": "three", "4": "four", "5": "five",
    "6": "six", "7": "seven", "8": "eight", "9": "nine", "10": "ten",
    "11": "eleven", "12": "twelve", "13": "thirteen", "14": "fourteen",
    "15": "fifteen", "16": "sixteen", "17": "seventeen", "18": "eighteen",
    "19": "nineteen", "20": "twenty", "30": "thirty", "40": "forty",
    "50": "fifty", "60": "sixty", "70": "seventy", "80": "eighty", "90": "ninety",
}

# 常见缩写展开，避免 "I'm" 与 "I am" 被当成两个不同的词
_CONTRACTIONS = {
    "i'm": ["i", "am"],
    "it's": ["it", "is"],
    "he's": ["he", "is"],
    "she's": ["she", "is"],
    "that's": ["that", "is"],
    "there's": ["there", "is"],
    "don't": ["do", "not"],
    "doesn't": ["does", "not"],
    "can't": ["can", "not"],
    "cannot": ["can", "not"],
    "i'd": ["i", "would"],
    "i've": ["i", "have"],
    "you're": ["you", "are"],
    "we're": ["we", "are"],
    "they're": ["they", "are"],
}


def normalize(text: str) -> str:
    return _SPACE.sub(" ", _PUNCT.sub(" ", text.lower())).strip()


def tokenize(text: str) -> list[str]:
    """归一化并展开缩写/数字，返回词列表。

    数字归一化是为了对齐：「three」与识别出的「3」必须视为同一个词，
    否则标准录音会被误判成读错（实测踩过）。
    """
    norm = normalize(text)
    raw = norm.split(" ") if norm else []
    out: list[str] = []
    for tok in raw:
        tok = tok.strip("'")
        if not tok:
            continue
        if tok in _NUMBER_WORDS:
            out.append(_NUMBER_WORDS[tok])
            continue
        out.extend(_CONTRACTIONS.get(tok, [tok]))
    return out


def strip_stress(phones: list[str]) -> list[str]:
    """ARPAbet 去掉重音数字：IY1 / IY0 -> IY。"""
    return [p.rstrip("012") for p in phones]
