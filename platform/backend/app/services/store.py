"""Small database helpers shared by the simulator and the ingest route."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.orm import Session

from ..models import Event, Reading


def insert_ignore(db: Session, model, rows: list[dict]) -> None:
    """Bulk insert; a row that already exists (same unique key) is skipped, so concurrent writers are safe."""
    if not rows:
        return
    ins = (postgresql if db.get_bind().dialect.name == "postgresql" else sqlite).insert(model.__table__)
    for i in range(0, len(rows), 500):
        db.execute(ins.on_conflict_do_nothing(), rows[i:i + 500])


def add_readings(db: Session, rows: list[dict]) -> None:
    insert_ignore(db, Reading, rows)


def add_events(db: Session, rows: list[dict]) -> None:
    insert_ignore(db, Event, rows)


def utcnow() -> datetime:
    return datetime.utcnow().replace(microsecond=0)
