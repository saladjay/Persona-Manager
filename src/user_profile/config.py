"""Config helpers for explicit tag definitions."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Optional

import yaml

DEFAULT_EXPLICIT_TAGS_CONFIG = (
    Path(__file__).resolve().parents[2] / "explicit_tags_2025-01-27.yaml"
)

_AGE_SEGMENTS: list[tuple[int, Optional[int], str, str]] = [
    (0, 17, "MINOR", "0-17"),
    (18, 24, "YOUNG_ADULT", "18-24"),
    (25, 34, "ADULT", "25-34"),
    (35, 44, "MATURE", "35-44"),
    (45, 54, "MIDDLE_AGED", "45-54"),
    (55, None, "SENIOR", "55+"),
]

_GENDER_CODES = {
    "male": ("MALE", "男"),
    "female": ("FEMALE", "女"),
    "unknown": ("UNKNOWN", "未知"),
}


class ExplicitTagValidationError(ValueError):
    """Raised when explicit tag value fails validation."""


@dataclass(frozen=True)
class ExplicitTagInfo:
    """Explicit tag definition from config."""

    id: int
    code: str
    name: str
    category: str


class ExplicitTagsConfig:
    """Container for explicit tag configuration."""

    def __init__(self, version: str, tags: list[ExplicitTagInfo]) -> None:
        self.version = version
        self.tags = list(tags)
        self._by_code = {tag.code: tag for tag in tags}
        self._categories = {tag.category.upper() for tag in tags}

    @property
    def codes(self) -> list[str]:
        return [tag.code for tag in self.tags]

    @property
    def categories(self) -> set[str]:
        return set(self._categories)

    def get_detail(self, code: str) -> Optional[ExplicitTagInfo]:
        return self._by_code.get(code)

    def list_details(self, category: Optional[str] = None) -> list[ExplicitTagInfo]:
        if category is None:
            return list(self.tags)
        return [tag for tag in self.tags if tag.category == category]


_CONFIG_CACHE: dict[Path, ExplicitTagsConfig] = {}


def load_explicit_tags_config(
    path: Path | str = DEFAULT_EXPLICIT_TAGS_CONFIG,
) -> ExplicitTagsConfig:
    config_path = Path(path).resolve()
    if config_path in _CONFIG_CACHE:
        return _CONFIG_CACHE[config_path]

    data = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    if not data or "tags" not in data:
        raise ValueError(f"Invalid explicit tag config: {config_path}")

    version = str(data.get("version", ""))
    tags: list[ExplicitTagInfo] = []
    for item in data.get("tags", []):
        tags.append(
            ExplicitTagInfo(
                id=int(item["id"]),
                code=str(item["code"]),
                name=str(item["name"]),
                category=str(item["category"]),
            )
        )

    tags.extend(_build_hardcoded_explicit_tags())

    config = ExplicitTagsConfig(version=version, tags=tags)
    _CONFIG_CACHE[config_path] = config
    return config


def get_explicit_tag_codes(
    category: Optional[str] = None,
    config: Optional[ExplicitTagsConfig] = None,
) -> list[str]:
    cfg = config or load_explicit_tags_config()
    if category is None:
        return cfg.codes
    return [tag.code for tag in cfg.list_details(category)]


def get_explicit_tags(
    category: Optional[str] = None,
    config: Optional[ExplicitTagsConfig] = None,
) -> list[str]:
    return get_explicit_tag_codes(category=category, config=config)


def get_explicit_tag_detail(
    code: str,
    config: Optional[ExplicitTagsConfig] = None,
) -> Optional[ExplicitTagInfo]:
    cfg = config or load_explicit_tags_config()
    return cfg.get_detail(code)


def get_explicit_tag_details(
    category: Optional[str] = None,
    config: Optional[ExplicitTagsConfig] = None,
) -> list[ExplicitTagInfo]:
    cfg = config or load_explicit_tags_config()
    return cfg.list_details(category)


def validate_explicit_tag_codes(
    values: Iterable[object],
    config: Optional[ExplicitTagsConfig] = None,
) -> None:
    cfg = config or load_explicit_tags_config()
    # Create a case-insensitive lookup set
    codes_lower = {code.lower() for code in cfg.codes}
    invalid = [str(v) for v in values if str(v).lower() not in codes_lower]
    if invalid:
        raise ExplicitTagValidationError(
            f"Invalid explicit tag value(s) {invalid}"
        )


def normalize_explicit_tag_codes(
    values: Iterable[object],
    config: Optional[ExplicitTagsConfig] = None,
) -> list[str]:
    """Normalize explicit tag codes to uppercase format.
    
    Args:
        values: Input tag codes (case-insensitive)
        config: Optional explicit tags config
        
    Returns:
        List of normalized (uppercase) tag codes
        
    Raises:
        ExplicitTagValidationError: If any value is invalid
    """
    cfg = config or load_explicit_tags_config()
    # Create a case-insensitive lookup map
    codes_map = {code.lower(): code for code in cfg.codes}
    
    normalized = []
    invalid = []
    for v in values:
        v_lower = str(v).lower()
        if v_lower in codes_map:
            normalized.append(codes_map[v_lower])
        else:
            invalid.append(str(v))
    
    if invalid:
        raise ExplicitTagValidationError(
            f"Invalid explicit tag value(s) {invalid}"
        )
    
    return normalized


def validate_explicit_tag_value(
    category: str,
    value: object,
    config: Optional[ExplicitTagsConfig] = None,
) -> None:
    cfg = config or load_explicit_tags_config()
    category_upper = category.upper()
    if category_upper == "AGE":
        _validate_age_value(value)
        return
    if category_upper == "GENDER":
        _validate_gender_value(value)
        return
    if category_upper not in cfg.categories:
        return

    values: Iterable[str]
    if isinstance(value, (list, tuple, set)):
        values = [str(v) for v in value]
    else:
        values = [str(value)]

    invalid = [v for v in values if v not in cfg.codes]
    if invalid:
        raise ExplicitTagValidationError(
            f"Invalid explicit tag value(s) {invalid} for category {category}"
        )


def _build_hardcoded_explicit_tags() -> list[ExplicitTagInfo]:
    tags: list[ExplicitTagInfo] = []
    tag_id = 1001
    for _, _, code, name in _AGE_SEGMENTS:
        tags.append(
            ExplicitTagInfo(
                id=tag_id,
                code=code,
                name=name,
                category="AGE",
            )
        )
        tag_id += 1

    for key, (code, name) in _GENDER_CODES.items():
        tags.append(
            ExplicitTagInfo(
                id=tag_id,
                code=code,
                name=name,
                category="GENDER",
            )
        )
        tag_id += 1
    return tags


def _normalize_age_value(value: object) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        if value < 0:
            return None
        return int(value)
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        try:
            numeric = float(text)
        except ValueError:
            return None
        if numeric < 0:
            return None
        return int(numeric)
    return None


def _age_segment_code(age: int) -> str | None:
    for start, end, code, _ in _AGE_SEGMENTS:
        if end is None:
            if age >= start:
                return code
            continue
        if start <= age <= end:
            return code
    return None


def _age_segment_label(age: int) -> str | None:
    for start, end, _, label in _AGE_SEGMENTS:
        if end is None:
            if age >= start:
                return label
            continue
        if start <= age <= end:
            return label
    return None


def get_age_segment_code(age: object) -> str | None:
    normalized = _normalize_age_value(age)
    if normalized is None:
        return None
    return _age_segment_code(normalized)


def get_age_segment_label(age: object) -> str | None:
    normalized = _normalize_age_value(age)
    if normalized is None:
        return None
    return _age_segment_label(normalized)


def _validate_age_value(value: object) -> None:
    values = value if isinstance(value, (list, tuple, set)) else [value]
    invalid: list[object] = []
    for item in values:
        age = _normalize_age_value(item)
        if age is None or _age_segment_code(age) is None:
            invalid.append(item)
    if invalid:
        raise ExplicitTagValidationError(
            f"Invalid age value(s) {invalid} for category AGE"
        )


def _validate_gender_value(value: object) -> None:
    values = value if isinstance(value, (list, tuple, set)) else [value]
    invalid: list[object] = []
    for item in values:
        normalized = str(item).strip().lower()
        if normalized not in _GENDER_CODES:
            invalid.append(item)
    if invalid:
        raise ExplicitTagValidationError(
            f"Invalid gender value(s) {invalid} for category GENDER"
        )
