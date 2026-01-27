from __future__ import annotations

from typing import Any


def intimacy_label_zh(value: int) -> str:
    if value <= 20:
        return "陌生期"
    if value <= 40:
        return "熟人期"
    if value <= 60:
        return "朋友期"
    if value <= 80:
        return "亲密期"
    return "羁绊期"


def intimacy_label_en(value: int) -> str:
    if value <= 20:
        return "stranger"
    if value <= 40:
        return "acquaintance"
    if value <= 60:
        return "friend"
    if value <= 80:
        return "intimate"
    return "bonded"


def is_recovery_stage(value: Any) -> bool:
    return isinstance(value, str) and (value.strip() == "修复期" or value.strip() == "Recovery")


def normalize_intimacy_level(value: Any) -> int:
    if isinstance(value, (int, float)):
        return max(0, min(100, int(value)))

    if isinstance(value, str):
        text = value.strip()
        mapping = {
            "陌生期": 10,
            "熟人期": 30,
            "熟悉期": 30,
            "朋友期": 50,
            "亲密期": 70,
            "羁绊期": 90,
            "修复期": 50,
            "stranger": 10,
            "acquaintance": 30,
            "friend": 50,
            "intimate": 70,
            "bonded": 90,
        }
        if text in mapping:
            return mapping[text]
        try:
            return max(0, min(100, int(float(text))))
        except Exception:
            return 3

    return 3
