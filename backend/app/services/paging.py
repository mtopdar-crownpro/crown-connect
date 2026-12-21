"""Opaque keyset cursors with a stable order (spec 7.1)."""

import base64
import binascii
import json
import uuid
from collections.abc import Callable
from datetime import datetime
from typing import Any

from sqlalchemy import Select, tuple_
from sqlalchemy.orm import Session

from app.core.errors import ApiError


def _encode(value: datetime | int, id_: uuid.UUID) -> str:
    raw = value.isoformat() if isinstance(value, datetime) else value
    return base64.urlsafe_b64encode(json.dumps([raw, str(id_)]).encode()).decode()


def _decode(cursor: str, sort_type: type) -> tuple[datetime | int, uuid.UUID]:
    try:
        raw, id_ = json.loads(base64.urlsafe_b64decode(cursor))
        if sort_type is datetime:
            value: datetime | int = datetime.fromisoformat(raw)
            if value.tzinfo is None:
                raise ValueError("naive datetime")
        else:
            value = raw
            if type(value) is not int or abs(value) >= 2**31:
                raise ValueError("not a sort position")
        return value, uuid.UUID(id_)
    except (ValueError, TypeError, AttributeError, binascii.Error) as exc:
        raise ApiError(422, "VALIDATION_FAILED", "Request validation failed",
                       [{"field": "cursor", "message": "Invalid cursor"}]) from exc


def paginate(db: Session, stmt: Select, model: Any, column: Any, key: Callable[[Any], Any], *,
             cursor: str | None, limit: int, descending: bool = True, sort_type: type = datetime):
    """Return (rows, next_cursor). `key` reads from a row the value that `column` sorts by."""
    if cursor:
        position = tuple_(*_decode(cursor, sort_type))
        here = tuple_(column, model.id)
        stmt = stmt.where(here < position if descending else here > position)
    order = (column.desc(), model.id.desc()) if descending else (column.asc(), model.id.asc())
    rows = list(db.scalars(stmt.order_by(*order).limit(limit + 1)))
    more, rows = len(rows) > limit, rows[:limit]
    return rows, _encode(key(rows[-1]), rows[-1].id) if more else None
