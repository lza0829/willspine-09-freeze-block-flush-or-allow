from __future__ import annotations
from datetime import datetime, timezone


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def row(r) -> dict:
    return dict(r) if r is not None else {}


def rows(rs) -> list[dict]:
    return [dict(x) for x in rs]
