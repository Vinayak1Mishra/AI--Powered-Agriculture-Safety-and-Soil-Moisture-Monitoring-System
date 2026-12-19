"""What happens when a real field node (ESP32) reports in: validate, store, decide the pump, raise alerts."""
from __future__ import annotations

import json
import logging
import urllib.parse
import urllib.request
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import config
from ..models import Device, Event, Reading
from . import control, store

log = logging.getLogger("agrisense")
EVENT_COOLDOWN = timedelta(minutes=10)      # one alert of each kind per 10 minutes per field
THROTTLE_S = 10                              # readings closer together than this are merged into one row


def telegram(text: str) -> bool:
    """Optional alert to the owner's Telegram chat (token and chat id come from environment variables)."""
    if not (config.TELEGRAM_BOT_TOKEN and config.TELEGRAM_CHAT_ID):
        return False
    try:
        data = urllib.parse.urlencode({"chat_id": config.TELEGRAM_CHAT_ID, "text": text}).encode()
        urllib.request.urlopen(f"https://api.telegram.org/bot{config.TELEGRAM_BOT_TOKEN}/sendMessage", data, timeout=4)
        return True
    except Exception as exc:  # noqa: BLE001
        log.warning("telegram failed: %s", type(exc).__name__)
        return False


def _num(v):
    try:
        return None if v is None else float(v)
    except (TypeError, ValueError):
        return None


def _flag(v) -> int:
    return 1 if str(v).strip().lower() in ("1", "true", "yes", "on") else 0


def _run_minutes(db: Session, dev: Device, now: datetime) -> float:
    rows = db.scalars(select(Reading).where(Reading.device_id == dev.id).order_by(Reading.ts.desc()).limit(60)).all()
    first = None
    for r in rows:
        if not r.pump:
            break
        first = r.ts
    return (now - first).total_seconds() / 60 if first else 0.0


def _detection_events(db: Session, dev: Device, payload: dict, now: datetime, fire_message: str) -> list[dict]:
    """Fire, intruder, animal and bird reports become events, at most one of each kind per cool-down."""
    detections = [("fire", _flag(payload.get("fire")), "critical", fire_message),
                  ("intruder", _flag(payload.get("intruder")), "warn", "Unknown person detected near the field"),
                  ("animal", int(_num(payload.get("animal")) or 0) > 0, "warn", "Animal detected in the field"),
                  ("bird", int(_num(payload.get("bird")) or 0) > 0, "info", "Birds detected on the crop")]
    out: list[dict] = []
    for kind, hit, sev, msg in detections:
        if not hit:
            continue
        recent = db.scalars(select(Event.id).where(Event.device_id == dev.id, Event.kind == kind,
                                                   Event.ts >= now - EVENT_COOLDOWN).limit(1)).first()
        if recent is None:
            out.append({"device_id": dev.id, "ts": now, "kind": kind, "severity": sev, "message": msg})
            if sev != "info":
                telegram(f"[{dev.name}] {msg}")
    return out


def _vision_report(db: Session, dev: Device, payload: dict, now: datetime) -> dict:
    """The camera program reports what it saw. It makes events, but never a sensor row and never moves the pump,
    so a camera on the same field node cannot blank out the soil-moisture card."""
    events = _detection_events(db, dev, payload, now, fire_message="Fire detected by the camera (flame colour test)")
    store.add_events(db, events)
    last = db.scalars(select(Reading).where(Reading.device_id == dev.id).order_by(Reading.ts.desc()).limit(1)).first()
    if last is not None and _flag(payload.get("fire")) and (now - last.ts) < timedelta(minutes=10):
        last.fire = 1
    dev.last_seen = now
    db.commit()
    return {"ok": True, "source": "vision", "events": len(events), "pump": int(dev.pump_on), "next_report_in_s": 5}


def ingest(db: Session, dev: Device, payload: dict, now: datetime | None = None) -> dict:
    """Store one reading from a field node and answer with the pump command the node should follow."""
    now = now or store.utcnow()
    if payload.get("source") == "vision":
        return _vision_report(db, dev, payload, now)
    vals = {ch: _num(payload.get(ch)) for ch in ("moisture", "temperature", "humidity")}
    bad = [ch for ch, v in vals.items() if v is not None and not control.valid_reading(ch, v)]
    for ch in bad:
        vals[ch] = None                                  # keep the row, drop the impossible value
    last = db.scalars(select(Reading).where(Reading.device_id == dev.id).order_by(Reading.ts.desc()).limit(1)).first()
    fire = _flag(payload.get("fire"))

    pump, reason = control.decide_pump(dev.crop, vals["moisture"], dev.pump_on, dev.pump_mode,
                                       _run_minutes(db, dev, now), last.moisture if last else None)
    if last is not None and (now - last.ts).total_seconds() < THROTTLE_S:
        # several values arriving within seconds (the old scripts send one value per call): merge into the same row
        for ch, v in vals.items():
            if v is not None:
                setattr(last, ch, v)
        last.pump, last.fire = pump, max(last.fire, fire)
    else:
        store.add_readings(db, [{"device_id": dev.id, "ts": now, "moisture": vals["moisture"],
                                 "temperature": vals["temperature"], "humidity": vals["humidity"],
                                 "pump": pump, "fire": fire}])
    events: list[dict] = []
    if pump != int(dev.pump_on):
        sev, msg = control.pump_event(pump, reason)
        events.append({"device_id": dev.id, "ts": now, "kind": "pump", "severity": sev, "message": msg})
    for ch in bad:
        events.append({"device_id": dev.id, "ts": now, "kind": "sensor_fault", "severity": "warn",
                       "message": f"{ch} value {payload.get(ch)} is impossible, ignored. Check the sensor."})
    events += _detection_events(db, dev, payload, now, fire_message="Fire detected by the flame sensor")
    store.add_events(db, events)
    dev.pump_on = bool(pump)
    dev.last_seen = now
    db.commit()
    return {"ok": True, "pump": pump, "reason": reason, "ignored": bad, "next_report_in_s": 60}
