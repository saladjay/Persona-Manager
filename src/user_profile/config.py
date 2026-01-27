"""Config helpers for explicit tag definitions."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Optional

import yaml

DEFAULT_EXPLICIT_TAGS_CONFIG = (
    Path(__file__).resolve().parents[2] / "explicit_tags_2025-01-27.yaml"
)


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
    invalid = [str(v) for v in values if str(v) not in cfg.codes]
    if invalid:
        raise ExplicitTagValidationError(
            f"Invalid explicit tag value(s) {invalid}"
        )


def validate_explicit_tag_value(
    category: str,
    value: object,
    config: Optional[ExplicitTagsConfig] = None,
) -> None:
    cfg = config or load_explicit_tags_config()
    if category.upper() not in cfg.categories:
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
