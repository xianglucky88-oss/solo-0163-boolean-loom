"""Exact rational helpers and deterministic JSON serialization."""

from __future__ import annotations

import hashlib
import json
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any, Mapping


MIN_TRAINABLE_PRIOR = Fraction(1, 100)
MAX_TRAINABLE_PRIOR = Fraction(99, 100)


class RationalError(ValueError):
    """Base class for rational batch training contract errors."""


def as_fraction(value: Any, name: str = "rational") -> Fraction:
    """Convert the supported exact scalar representations to Fraction."""
    if value is None:
        raise RationalError(f"{name} is required")
    if isinstance(value, Fraction):
        return value
    if isinstance(value, bool):
        return Fraction(int(value))
    if isinstance(value, int):
        return Fraction(value)
    if isinstance(value, Decimal):
        return Fraction(value)
    if isinstance(value, float):
        # JSON clients should use decimal strings; accepting float keeps the
        # Python API usable without introducing an approximate arithmetic path.
        return Fraction(value)
    if isinstance(value, str):
        text = value.strip()
        if not text:
            raise RationalError(f"{name} is empty")
        try:
            return Fraction(text)
        except (ValueError, ZeroDivisionError) as exc:
            raise RationalError(f"invalid rational {name}: {value!r}") from exc
    if isinstance(value, Mapping):
        for numerator_key, denominator_key in (
            ("numerator", "denominator"),
            ("num", "den"),
            ("n", "d"),
        ):
            if numerator_key in value and denominator_key in value:
                return as_fraction(value[numerator_key], f"{name}.{numerator_key}") / as_fraction(
                    value[denominator_key], f"{name}.{denominator_key}"
                )
    if isinstance(value, (list, tuple)) and len(value) == 2:
        return as_fraction(value[0], f"{name}[0]") / as_fraction(value[1], f"{name}[1]")
    raise RationalError(f"unsupported rational {name}: {value!r}")


def rational_text(value: Fraction) -> str:
    return str(value)


def jsonable(value: Any) -> Any:
    """Convert exact Fraction/Decimal values to canonical JSON strings."""
    if isinstance(value, Fraction):
        return str(value)
    if isinstance(value, Decimal):
        return str(Fraction(value))
    if isinstance(value, Mapping):
        return {str(key): jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(item) for item in value]
    if isinstance(value, Path):
        return str(value)
    if value is None or isinstance(value, (str, int, bool, float)):
        return value
    raise TypeError(f"value is not JSON serializable: {type(value)!r}")


def canonical_json(value: Any) -> str:
    return json.dumps(
        jsonable(value),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )


def digest(value: Any) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def id_sort_key(observation_id: Any) -> tuple[str, str]:
    return (type(observation_id).__name__, str(observation_id))


def first_present(mapping: Mapping[str, Any], keys: tuple[str, ...]) -> Any:
    for key in keys:
        if key in mapping and mapping[key] is not None:
            return mapping[key]
    return None


def read_json_file(path: str | Path) -> Any:
    path = Path(path)
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle, parse_float=Decimal)
