"""Shared data model: a Conversation holds an ordered list of Messages."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone


@dataclass
class Message:
    role: str  # "user", "assistant", or "reasoning" (DeepSeek thinking, only on request)
    text: str
    created_at: str | None = None  # ISO 8601 in UTC, e.g. "2025-03-01T14:05:09Z"


@dataclass
class Conversation:
    source: str  # "chatgpt", "claude" or "deepseek"
    id: str
    title: str
    created_at: str | None
    messages: list[Message] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Conversation":
        return cls(
            source=d["source"],
            id=d["id"],
            title=d["title"],
            created_at=d.get("created_at"),
            messages=[Message(**m) for m in d.get("messages", [])],
        )


def _utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def iso_from_epoch(value) -> str | None:
    """Unix seconds (int, float or numeric text) -> ISO 8601 UTC; None if missing or invalid."""
    if value is None or isinstance(value, bool):
        return None
    try:
        return _utc(datetime.fromtimestamp(float(value), tz=timezone.utc))
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def iso_from_string(value) -> str | None:
    """ISO 8601 text (ending in Z, an offset, or nothing = UTC) -> ISO 8601 UTC; None if invalid."""
    if not value or not isinstance(value, str):
        return None
    try:
        dt = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return _utc(dt)
