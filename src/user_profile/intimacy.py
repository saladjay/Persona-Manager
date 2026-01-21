from __future__ import annotations

from typing import Any


def intimacy_label_zh(value: int) -> str:
    if value < 30:
        return "陌生期" # 0-29 陌生期
    if value < 60:
        return "熟悉期" # 30-59 熟悉期
    return "亲密期" # 60-100 亲密期


def intimacy_label_en(value: int) -> str:
    if value < 30:
        return "Stranger" # 0-29 Stranger
    if value < 60:
        return "Familiar" # 30-59 Familiar
    return "Intimate" # 60-100 Intimate


def is_recovery_stage(value: Any) -> bool:
    return isinstance(value, str) and (value.strip() == "修复期" or value.strip() == "Recovery")


def normalize_intimacy_level(value: Any) -> int:
    if isinstance(value, (int, float)):
        return max(0, min(101, int(value)))

    if isinstance(value, str):
        text = value.strip()
        mapping = {
            "陌生期": 20,   # 0-29 陌生期
            "熟悉期": 50,   # 30-59 熟悉期
            "亲密期": 80,   # 60-100 亲密期
            "修复期": 50,   # 30-59 熟悉期
        }
        if text in mapping:
            return mapping[text]
        try:
            return max(0, min(101, int(float(text))))
        except Exception:
            return 3

    return 3
