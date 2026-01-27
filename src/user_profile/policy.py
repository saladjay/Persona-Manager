from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Final, Iterable

from .models import TraitVector


Level = str


@dataclass(frozen=True)
class PolicyResult:
    tags: list[str]
    instructions: list[str]


DEFAULT_LOW_THRESHOLD: Final[float] = 0.3
DEFAULT_HIGH_THRESHOLD: Final[float] = 0.7


def discretize(value: float, *, low: float = DEFAULT_LOW_THRESHOLD, high: float = DEFAULT_HIGH_THRESHOLD) -> Level:
    if value < low:
        return "LOW"
    if value < high:
        return "MEDIUM"
    return "HIGH"


@lru_cache(maxsize=1)
def load_rule_table() -> dict[str, Any]:
    path = Path(__file__).with_name("rule_table.json")
    with open(path, "r", encoding="utf-8") as f:
        raw = json.load(f)
    return raw if isinstance(raw, dict) else {}


def compile_trait_vector_to_policy(
    trait_vector: TraitVector | None,
    *,
    rule_table: dict[str, Any] | None = None,
) -> PolicyResult:
    if trait_vector is None:
        return PolicyResult(tags=[], instructions=[])

    table = rule_table or load_rule_table()
    thresholds = table.get("thresholds") if isinstance(table, dict) else None
    low = DEFAULT_LOW_THRESHOLD
    high = DEFAULT_HIGH_THRESHOLD
    if isinstance(thresholds, dict):
        try:
            low = float(thresholds.get("low", low))
            high = float(thresholds.get("high", high))
        except Exception:
            low = DEFAULT_LOW_THRESHOLD
            high = DEFAULT_HIGH_THRESHOLD

    rules = table.get("rules") if isinstance(table, dict) else None
    if not isinstance(rules, dict):
        return PolicyResult(tags=[], instructions=[])

    tag_conflicts = table.get("tag_conflicts") if isinstance(table, dict) else None
    if not isinstance(tag_conflicts, dict):
        tag_conflicts = {}

    # Track best score per tag/instruction to allow stable ordering.
    tag_scores: dict[str, tuple[int, int]] = {}
    instruction_scores: dict[str, tuple[int, int]] = {}

    # group -> (priority, strength, tag, instruction)
    grouped: dict[str, tuple[int, int, str, str]] = {}

    for trait_name, rule_by_level in rules.items():
        if not isinstance(trait_name, str) or not isinstance(rule_by_level, dict):
            continue

        state = trait_vector.traits.get(trait_name)
        value = float(state.value) if state is not None else 0.5
        level = discretize(value, low=low, high=high)
        payload = rule_by_level.get(level)
        if not isinstance(payload, dict):
            continue

        enabled_value = payload.get("enabled")
        if isinstance(enabled_value, bool) and not enabled_value:
            continue

        priority = 0
        try:
            if payload.get("priority") is not None:
                priority = int(payload.get("priority"))
        except Exception:
            priority = 0

        tag = str(payload.get("tag") or "").strip()
        instruction = str(payload.get("instruction") or "").strip()
        group = str(payload.get("group") or "").strip()

        if not tag and not instruction:
            continue

        strength = 1 if level == "MEDIUM" else 2

        if group:
            prev = grouped.get(group)
            candidate = (priority, strength, tag, instruction)
            if prev is None or candidate > prev:
                grouped[group] = candidate
            continue

        if tag:
            prev = tag_scores.get(tag)
            score = (priority, strength)
            if prev is None or score > prev:
                tag_scores[tag] = score
        if instruction:
            prev = instruction_scores.get(instruction)
            score = (priority, strength)
            if prev is None or score > prev:
                instruction_scores[instruction] = score

    for _, (priority, strength, tag, instruction) in grouped.items():
        if tag:
            prev = tag_scores.get(tag)
            score = (priority, strength)
            if prev is None or score > prev:
                tag_scores[tag] = score
        if instruction:
            prev = instruction_scores.get(instruction)
            score = (priority, strength)
            if prev is None or score > prev:
                instruction_scores[instruction] = score

    # Resolve tag conflicts by keeping the higher-scored tag.
    final_tags: dict[str, tuple[int, int]] = dict(tag_scores)
    for tag, score in list(tag_scores.items()):
        conflicts = tag_conflicts.get(tag)
        if not isinstance(conflicts, list):
            continue
        for other in conflicts:
            if not isinstance(other, str) or other not in tag_scores:
                continue
            other_score = tag_scores[other]
            if other_score > score:
                final_tags.pop(tag, None)
            elif other_score < score:
                final_tags.pop(other, None)
            else:
                # Tie-break: keep lexicographically smaller tag.
                if other < tag:
                    final_tags.pop(tag, None)
                else:
                    final_tags.pop(other, None)

    tags = [
        t
        for t, _ in sorted(
            final_tags.items(),
            key=lambda kv: (-kv[1][0], -kv[1][1], kv[0]),
        )
    ]
    instructions = [
        s
        for s, _ in sorted(
            instruction_scores.items(),
            key=lambda kv: (-kv[1][0], -kv[1][1], kv[0]),
        )
    ]
    return PolicyResult(tags=tags, instructions=instructions)


def format_policy_instructions(instructions: Iterable[str], *, prefix: str = "- ") -> str:
    lines = [f"{prefix}{s}" for s in instructions if str(s).strip()]
    return "\n".join(lines)
