"""Field simulator: stands in for the sensors until real hardware is connected.

It does not fake a picture, it runs a small physical model every 5 minutes (day/night temperature, humidity,
evaporation, rain, irrigation) and writes rows into the SAME tables, with the SAME irrigation controller, that a
real ESP32 uses through POST /api/ingest. A device that has real hardware later just stops being 'simulated'.

It is a pure function of (device seed, time), so the history is identical after a restart and nothing has to run
in the background (important on serverless hosting): when someone opens the dashboard, missing steps are filled in.
"""
from __future__ import annotations

import math
import random
from datetime import datetime, time, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import config
from ..models import Device, Reading
from . import control, store

STEP = timedelta(minutes=config.STEP_MINUTES)
SPECIES = ["cow", "dog", "goat", "nilgai"]


def floor_step(dt: datetime) -> datetime:
    return dt.replace(minute=dt.minute - dt.minute % config.STEP_MINUTES, second=0, microsecond=0)


def _params(seed: int) -> dict:
    r = random.Random(seed * 7919 + 1)
    return {"t_mean": r.uniform(22, 26), "t_amp": r.uniform(6, 8), "h_base": r.uniform(0, 6),
            "evap": r.uniform(0.9, 1.15), "rain_p": r.uniform(0.10, 0.20), "m0": r.uniform(36, 44)}


def _day(seed: int, p: dict, date) -> dict:
    r = random.Random(f"{seed}|{date.isoformat()}")
    rain = r.random() < p["rain_p"]
    return {"shift": r.uniform(-3, 3), "rain_start": r.uniform(0, 21) if rain else None,
            "rain_dur": r.uniform(1, 3), "rain_gain": r.uniform(0.3, 0.7)}


def simulate_step(dev: Device, ts: datetime, state: dict) -> tuple[dict, list[dict]]:
    """Advance one step. `state` holds the hidden soil moisture, the pump and how long it has been running."""
    p = _params(dev.sim_seed)
    local = ts + timedelta(hours=config.SIM_UTC_OFFSET_H)
    hour = local.hour + local.minute / 60
    night = hour < 6 or hour >= 18
    day = _day(dev.sim_seed, p, local.date())
    rng = random.Random(f"{dev.sim_seed}|{int(ts.timestamp())}")

    temp = p["t_mean"] + day["shift"] + p["t_amp"] * math.sin(2 * math.pi * (hour - 9) / 24)
    hum = 62 - 2.4 * (temp - p["t_mean"]) + p["h_base"]
    raining = day["rain_start"] is not None and day["rain_start"] <= hour < day["rain_start"] + day["rain_dur"]
    if raining:
        temp -= 4
        hum += 22
    hum = min(max(hum + rng.gauss(0, 1.2), 15), 98)
    temp += rng.gauss(0, 0.2)

    # soil moisture: evaporation loss, rain and irrigation gain (percent per 5-minute step)
    m = state["m"]
    loss = 0.04 * p["evap"] * (0.5 + 0.06 * max(temp - 10, 0)) * (1 - hum / 150) * (m / 45)
    gain = (day["rain_gain"] if raining else 0.0) + (0.9 if state["pump_on"] else 0.0)
    m = min(max(m - loss + gain + rng.gauss(0, 0.05), 5.0), 95.0)
    state["m"] = m

    reported = m + rng.gauss(0, 0.3)
    if rng.random() < 0.0005:                         # a rare sensor glitch, for the anomaly detector to catch
        reported = rng.choice([0.0, 100.0])
    reported = round(reported, 1)

    pump, reason = control.decide_pump(dev.crop, reported, state["pump_on"], "auto", state["run_min"], state.get("prev"))
    state["run_min"] = state["run_min"] + config.STEP_MINUTES if pump else 0
    state["prev"] = reported if abs(reported - m) < 5 else state.get("prev", m)
    events: list[dict] = []
    if pump != int(state["pump_on"]):
        sev, msg = control.pump_event(pump, reason)
        events.append({"device_id": dev.id, "ts": ts, "kind": "pump", "severity": sev, "message": msg})
    state["pump_on"] = bool(pump)

    fire = 1 if rng.random() < 0.00012 else 0
    if fire:
        events.append({"device_id": dev.id, "ts": ts, "kind": "fire", "severity": "critical",
                       "message": "Fire detected: flame sensor and camera colour check both triggered"})
    elif rng.random() < 0.0004 * (3 if night else 1):
        events.append({"device_id": dev.id, "ts": ts, "kind": "intruder", "severity": "warn",
                       "message": "Unknown person detected near the field (face not in the owner list)"})
    elif rng.random() < 0.0035 * (2 if night else 1):
        events.append({"device_id": dev.id, "ts": ts, "kind": "animal", "severity": "warn",
                       "message": f"1 animal detected in the field ({rng.choice(SPECIES)})"})
    elif not night and rng.random() < 0.005:
        events.append({"device_id": dev.id, "ts": ts, "kind": "bird", "severity": "info",
                       "message": f"{rng.randint(2, 9)} birds detected on the crop"})

    row = {"device_id": dev.id, "ts": ts, "moisture": reported, "temperature": round(temp, 1),
           "humidity": round(hum, 1), "pump": int(pump), "fire": fire}
    return row, events


def ensure_history(db: Session, dev: Device, now: datetime | None = None) -> int:
    """Fill in every missing 5-minute step up to now. Safe to call often and from many instances at once."""
    now = now or store.utcnow()
    end = floor_step(now)
    last = db.scalars(select(Reading).where(Reading.device_id == dev.id).order_by(Reading.ts.desc()).limit(30)).all()
    if last and last[0].ts >= end:
        return 0
    start_day = datetime.combine((now - timedelta(days=config.HISTORY_DAYS)).date(), time.min)
    if not last or last[0].ts < start_day:
        t = start_day
        state = {"m": _params(dev.sim_seed)["m0"], "pump_on": False, "run_min": 0}
    else:
        t = last[0].ts + STEP
        recent = sorted(r.moisture for r in last[:3] if r.moisture is not None)
        run = 0
        for r in last:
            if not r.pump:
                break
            run += config.STEP_MINUTES
        state = {"m": recent[len(recent) // 2] if recent else 40.0, "pump_on": bool(last[0].pump), "run_min": run,
                 "prev": last[0].moisture}
    rows, events = [], []
    while t <= end:
        row, ev = simulate_step(dev, t, state)
        rows.append(row)
        events += ev
        t += STEP
    store.add_readings(db, rows)
    store.add_events(db, events)
    dev.last_seen = end
    dev.pump_on = state["pump_on"]
    db.commit()
    return len(rows)
