from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

import msgspec


class Model(msgspec.Struct, omit_defaults=True, kw_only=True, rename="camel", gc=False):
    """Wire object: snake_case attributes, camelCase JSON."""

    def to_dict(self) -> dict[str, Any]:
        value = msgspec.to_builtins(self)
        if not isinstance(value, dict):
            raise TypeError("to_dict expected a struct")
        return value

    def to_json(self) -> bytes:
        return msgspec.json.encode(self)


def to_dict(value: Any) -> Any:
    """JSON-ready builtins. Safe for pandas / json.dumps via default=str."""
    return msgspec.to_builtins(value)


def to_json(value: Any) -> bytes:
    return msgspec.json.encode(value)


def to_records(items: Any) -> list[dict[str, Any]]:
    """Rows for `pandas.DataFrame.from_records(...)`."""
    value = msgspec.to_builtins(items)
    if value is None:
        return []
    if isinstance(value, list):
        return [row if isinstance(row, dict) else {"value": row} for row in value]
    if isinstance(value, dict):
        return [value]
    return [{"value": value}]


def as_sequence(value: Sequence[str] | str | None) -> list[str] | None:
    if value is None:
        return None
    if isinstance(value, str):
        return [value]
    return list(value)


def format_time(value: datetime | str | None, *, name: str) -> str | None:
    if value is None or isinstance(value, str):
        return value
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{name} must be timezone-aware")
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


class Money(Model):
    amount_cents: int
    currency: str


class NamedPerson(Model):
    name: str


class Parent(Model):
    name: str
    country: str | None = None
    competitor_id: str | None = None


class Pool(Model):
    country: str
    jurisdiction: str


class PriceLevel(Model):
    price: float
    size: float | None = None
