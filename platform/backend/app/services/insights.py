"""Builds what the dashboard shows for one field: status, fire risk, forecast, advice, anomalies, savings."""
from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import config
from ..models import Device, Event, Reading
from . import control, ml, simulator, store

FIXED_TIMER_MIN_PER_DAY = 60        # what a plain timer would do: 2 x 30 minutes every day


def iso(dt: datetime | None) -> str | None:
    return dt.isoformat() + "Z" if dt else None


def status_of(dev: Device, now: datetime | None = None) -> dict:
    now = now or store.utcnow()
    if dev.kind == "simulated":
        return {"state": "simulated", "label": "Simulated data", "last_seen": iso(dev.last_seen)}
    if dev.last_seen is None:
        return {"state": "waiting", "label": "Waiting for the first reading", "last_seen": None}
    mins = (now - dev.last_seen).total_seconds() / 60
    if mins > config.OFFLINE_AFTER_MIN:
        return {"state": "offline", "label": f"Offline for {int(mins)} min", "last_seen": iso(dev.last_seen)}
    return {"state": "live", "label": "Live hardware", "last_seen": iso(dev.last_seen)}


def readings_since(db: Session, dev: Device, hours: int) -> list[Reading]:
    since = store.utcnow() - timedelta(hours=hours)
    return list(db.scalars(select(Reading).where(Reading.device_id == dev.id, Reading.ts >= since).order_by(Reading.ts)))


def latest(db: Session, dev: Device) -> Reading | None:
    return db.scalars(select(Reading).where(Reading.device_id == dev.id).order_by(Reading.ts.desc()).limit(1)).first()


def reading_dict(r: Reading | None) -> dict | None:
    if r is None:
        return None
    return {"ts": iso(r.ts), "moisture": r.moisture, "temperature": r.temperature, "humidity": r.humidity,
            "pump": r.pump, "fire": r.fire}


def downsample(rows: list[Reading], max_points: int = 240) -> list[dict]:
    if len(rows) <= max_points:
        return [reading_dict(r) for r in rows]
    size = -(-len(rows) // max_points)
    out = []
    for i in range(0, len(rows), size):
        chunk = rows[i:i + size]
        ok = lambda ch: [getattr(c, ch) for c in chunk if control.valid_reading(ch, getattr(c, ch))]  # noqa: E731
        avg = lambda v: round(sum(v) / len(v), 1) if v else None  # noqa: E731
        out.append({"ts": iso(chunk[-1].ts), "moisture": avg(ok("moisture")), "temperature": avg(ok("temperature")),
                    "humidity": avg(ok("humidity")), "pump": max(c.pump for c in chunk), "fire": max(c.fire for c in chunk)})
    return out


def sparkline(db: Session, dev: Device, hours: int = 24, points: int = 24) -> list[float]:
    rows = readings_since(db, dev, hours)
    return [d["moisture"] for d in downsample(rows, points) if d["moisture"] is not None]



def camera_summary(db: Session, dev: Device, now=None) -> dict:
    """What the camera reported recently, in the terms of the original dashboard cards."""
    now = now or store.utcnow()
    def n(kind, minutes):
        return len(db.scalars(select(Event.id).where(Event.device_id == dev.id, Event.kind == kind,
                                                     Event.ts >= now - timedelta(minutes=minutes))).all())
    return {"animal": n("animal", 60), "bird": n("bird", 60), "intruder": n("intruder", 15) > 0}


def summary(db: Session, dev: Device) -> dict:
    """Card data for the farm overview."""
    if dev.kind == "simulated":
        simulator.ensure_history(db, dev)
    r = latest(db, dev)
    crop = control.crop_of(dev.crop)
    now = store.utcnow()
    n_events = len(db.scalars(select(Event.id).where(Event.device_id == dev.id, Event.ts >= now - timedelta(hours=24),
                                                      Event.kind != "pump")).all())
    return {"id": dev.id, "name": dev.name, "zone": dev.zone, "crop": dev.crop, "crop_label": crop["label"],
            "band": [crop["dry"], crop["wet"]], "kind": dev.kind, "status": status_of(dev, now),
            "latest": reading_dict(r), "pump_mode": dev.pump_mode, "alerts_24h": n_events,
            "fire_risk": control.fire_risk(dev.crop, r.temperature, r.humidity, r.moisture, r.fire) if r else None,
            "spark": sparkline(db, dev), "camera": camera_summary(db, dev), "pump_on": bool(r.pump) if r else False}


def events_for(db: Session, device_id: int | None, limit: int = 40, include_pump: bool = True) -> list[dict]:
    q = select(Event, Device.name).join(Device, Device.id == Event.device_id).order_by(Event.ts.desc()).limit(limit)
    if device_id:
        q = q.where(Event.device_id == device_id)
    if not include_pump:
        q = q.where(Event.kind != "pump")
    return [{"id": e.id, "ts": iso(e.ts), "device_id": e.device_id, "device": name, "kind": e.kind,
             "severity": e.severity, "message": e.message} for e, name in db.execute(q).all()]


def detail(db: Session, dev: Device) -> dict:
    """Everything for the field page: status, forecast, advice, anomalies, week statistics."""
    if dev.kind == "simulated":
        simulator.ensure_history(db, dev)
    rows = readings_since(db, dev, config.HISTORY_DAYS * 24)
    r = rows[-1] if rows else None
    crop = control.crop_of(dev.crop)
    fc = ml.forecast(rows, dev.crop) if rows else {"ready": False, "hours_of_data": 0, "needed": ml.MIN_HOURS}
    an = ml.anomalies(rows) if rows else []
    good = [x.moisture for x in rows if control.valid_reading("moisture", x.moisture)]
    pump_min = sum(config.STEP_MINUTES for x in rows if x.pump)
    days = max(len(rows) * config.STEP_MINUTES / 1440, 1e-9)
    timer_min = FIXED_TIMER_MIN_PER_DAY * days
    return {"summary": {"id": dev.id, "name": dev.name, "zone": dev.zone, "crop": dev.crop, "crop_label": crop["label"],
                        "band": [crop["dry"], crop["wet"]], "kind": dev.kind, "status": status_of(dev),
                        "latest": reading_dict(r), "pump_mode": dev.pump_mode, "camera": camera_summary(db, dev),
                        "fire_risk": control.fire_risk(dev.crop, r.temperature, r.humidity, r.moisture, r.fire) if r else None},
            "forecast": fc, "anomalies": an, "advice": advice(dev, r, fc),
            "week": {"days": round(days, 1), "moisture_min": min(good) if good else None,
                     "moisture_max": max(good) if good else None,
                     "moisture_avg": round(sum(good) / len(good), 1) if good else None,
                     "pump_minutes": pump_min, "timer_minutes": round(timer_min),
                     "saved_percent": round(100 * (1 - pump_min / timer_min)) if timer_min > 0 else None,
                     "alerts": len([e for e in events_for(db, dev.id, 200, include_pump=False)])}}


def advice(dev: Device, r: Reading | None, fc: dict) -> dict:
    """One plain sentence the farmer can act on, plus the reasons behind it."""
    if r is None:
        return {"headline": "No data yet.", "reasons": ["The field node has not sent a reading."], "level": "info"}
    crop = control.crop_of(dev.crop)
    reasons: list[str] = []
    risk = control.fire_risk(dev.crop, r.temperature, r.humidity, r.moisture, r.fire)
    if r.fire:
        return {"headline": "Fire detected. Cut the power to the pump line and go to the field.",
                "reasons": ["The flame sensor reported fire."], "level": "critical"}
    m = r.moisture
    if m is None or not control.valid_reading("moisture", m):
        headline, level = "The soil sensor is giving a bad value. Check the sensor and its wiring.", "warn"
    elif r.pump:
        headline, level = "The pump is irrigating now. It switches off by itself at "f"{crop['wet']}% soil moisture.", "info"
        reasons.append(f"Soil moisture is {m:.0f}%, below the {crop['label']} band of {crop['dry']}-{crop['wet']}%, or "
                       "the pump was started by a manual override.")
    elif m < crop["dry"]:
        headline, level = f"Soil is dry ({m:.0f}%). Irrigate now.", "warn"
    elif fc.get("ready") and fc.get("hours_to_dry"):
        h = fc["hours_to_dry"]
        headline, level = f"No need to irrigate now. The soil should reach the dry limit in about {h} hour{'s' if h != 1 else ''}.", "ok"
        reasons.append(f"Forecast: {fc['points'][h - 1]['moisture']:.0f}% in {h} h, dry limit is {crop['dry']}%.")
    elif fc.get("ready"):
        headline, level = "No irrigation needed for the next 24 hours.", "ok"
        reasons.append(f"Forecast stays above the dry limit of {crop['dry']}% for the next 24 hours (if no one irrigates).")
    else:
        headline, level = "Soil moisture is inside the target band." if m >= crop["dry"] else "Soil is dry.", "ok"
    if risk["score"] is not None and risk["score"] >= 50:
        reasons.append(f"Fire risk is {risk['level']} ({risk['score']}/100): hot, dry air and dry soil.")
    if r.temperature is not None and r.temperature > 38:
        reasons.append("Air temperature is very high; heat stress is likely for the crop.")
    return {"headline": headline, "reasons": reasons, "level": level}
