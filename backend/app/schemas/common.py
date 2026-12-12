from functools import lru_cache
from zoneinfo import available_timezones

from pydantic import BaseModel, ConfigDict


class APIModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


@lru_cache
def _timezones() -> frozenset[str]:
    return frozenset(available_timezones())


def validate_timezone(value: str) -> str:
    if value not in _timezones():
        raise ValueError(f"Unknown timezone: {value}")
    return value


class OkResponse(BaseModel):
    ok: bool = True


def clean_tags(tags: list[str] | None) -> list[str] | None:
    """Lowercase, trim, de-duplicate (order-preserving) and bound tag lists."""
    if tags is None:
        return None
    out: list[str] = []
    for t in tags:
        t = " ".join(t.strip().lower().split())
        if not t:
            continue
        if len(t) > 40:
            raise ValueError("Tags must be 40 characters or fewer")
        if t not in out:
            out.append(t)
    if len(out) > 20:
        raise ValueError("At most 20 tags")
    return out


def clean_text(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value or None


class Page[T](BaseModel):
    items: list[T]
    total: int
