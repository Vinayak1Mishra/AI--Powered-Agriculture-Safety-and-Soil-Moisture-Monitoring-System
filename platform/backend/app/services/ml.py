"""The AI/ML part. numpy only (no heavy frameworks), so it runs inside a serverless function.

1. Soil-moisture forecast  - ridge regression, learned per field from its own history, rolled forward 24 hours.
2. Anomaly detection        - robust (median / MAD) spike test + range test + stuck-sensor test on every channel.
3. Irrigation advice        - the forecast tells when the soil will cross the crop's dry limit.
Every number the dashboard shows for accuracy is measured here on hours the model did not train on.
"""
from __future__ import annotations

import math
from collections import defaultdict
from datetime import datetime, timedelta

import numpy as np

from . import control

MIN_HOURS = 48
HORIZON = 24
RIDGE = 3.0
FEATURES = ["moisture", "temperature", "humidity", "pump", "hour_sin", "hour_cos", "last_change"]


def hourly(readings: list) -> list[dict]:
    """Average the 5-minute readings into hourly points (skipping broken values)."""
    b: dict[datetime, dict[str, list]] = defaultdict(lambda: defaultdict(list))
    for r in readings:
        k = r.ts.replace(minute=0, second=0, microsecond=0)
        for ch in ("moisture", "temperature", "humidity"):
            v = getattr(r, ch)
            if control.valid_reading(ch, v):
                b[k][ch].append(v)
        b[k]["pump"].append(r.pump)
    out = []
    for k in sorted(b):
        d = b[k]
        if not d["moisture"] or not d["temperature"] or not d["humidity"]:
            continue
        mo = sorted(d["moisture"])
        out.append({"ts": k, "moisture": mo[len(mo) // 2], "temperature": float(np.mean(d["temperature"])),
                    "humidity": float(np.mean(d["humidity"])), "pump": float(np.mean(d["pump"]))})
    # a gap in the data breaks the chain: keep only the most recent unbroken stretch
    for i in range(len(out) - 1, 0, -1):
        if out[i]["ts"] - out[i - 1]["ts"] > timedelta(hours=3):
            return out[i:]
    return out


def _x(m, t, h, pump, hour, last_change):
    return [m, t, h, pump, math.sin(2 * math.pi * hour / 24), math.cos(2 * math.pi * hour / 24), last_change]


def _design(h: list[dict]):
    X, y = [], []
    for i in range(1, len(h) - 1):
        a = h[i]
        X.append(_x(a["moisture"], a["temperature"], a["humidity"], a["pump"], a["ts"].hour, a["moisture"] - h[i - 1]["moisture"]))
        y.append(h[i + 1]["moisture"] - a["moisture"])
    return np.array(X, float), np.array(y, float)


def _fit(X: np.ndarray, y: np.ndarray) -> dict:
    mu, sd = X.mean(0), X.std(0) + 1e-9
    Z = np.hstack([np.ones((len(X), 1)), (X - mu) / sd])
    reg = RIDGE * np.eye(Z.shape[1])
    reg[0, 0] = 0
    w = np.linalg.solve(Z.T @ Z + reg, Z.T @ y)
    resid = y - Z @ w
    return {"w": w, "mu": mu, "sd": sd, "resid_sd": float(resid.std())}


def _predict_delta(model: dict, x: list[float]) -> float:
    z = (np.array(x, float) - model["mu"]) / model["sd"]
    return float(model["w"][0] + z @ model["w"][1:])


def _diurnal(h: list[dict]) -> dict[int, tuple[float, float]]:
    """Average temperature and humidity for each hour of the day (the 'typical day' used for the forecast)."""
    t, hu = defaultdict(list), defaultdict(list)
    for a in h[-24 * 5:]:
        t[a["ts"].hour].append(a["temperature"])
        hu[a["ts"].hour].append(a["humidity"])
    return {k: (float(np.mean(t[k])), float(np.mean(hu[k]))) for k in t}


def _roll(model, h_last, h_prev, diurnal, steps, pump=0.0, actual=None):
    """Roll the model forward. With `actual` (a list of hourly dicts) it uses the true weather and pump (for scoring)."""
    m, prev_m, ts = h_last["moisture"], h_prev["moisture"], h_last["ts"]
    cur = dict(h_last)
    out = []
    for s in range(steps):
        x = _x(m, cur["temperature"], cur["humidity"], cur["pump"] if actual else pump, ts.hour, m - prev_m)
        nm = min(max(m + _predict_delta(model, x), 0.0), 100.0)
        prev_m, m, ts = m, nm, ts + timedelta(hours=1)
        out.append({"ts": ts, "moisture": nm})
        if actual is not None:
            cur = actual[s + 1] if s + 1 < len(actual) else cur
        else:
            t_, hu_ = diurnal.get(ts.hour, (cur["temperature"], cur["humidity"]))
            cur = {"temperature": t_, "humidity": hu_, "pump": pump}
    return out


def evaluate(h: list[dict]) -> dict:
    """Train on everything except the last 24 hours, then score on those 24 hours."""
    hold = 24
    train, X_hold_start = h[:-hold], len(h) - hold
    if len(train) < MIN_HOURS - 4:
        return {}
    model = _fit(*_design(train))
    one_model, one_base, six_model, six_base = [], [], [], []
    for i in range(X_hold_start, len(h) - 1):
        a = h[i]
        x = _x(a["moisture"], a["temperature"], a["humidity"], a["pump"], a["ts"].hour, a["moisture"] - h[i - 1]["moisture"])
        one_model.append(abs(a["moisture"] + _predict_delta(model, x) - h[i + 1]["moisture"]))
        one_base.append(abs(a["moisture"] - h[i + 1]["moisture"]))
        if i + 6 < len(h):          # 6-hour-ahead, knowing the weather and pump of those hours
            f = _roll(model, a, h[i - 1], None, 6, actual=h[i:i + 7])
            six_model.append(abs(f[-1]["moisture"] - h[i + 6]["moisture"]))
            six_base.append(abs(a["moisture"] - h[i + 6]["moisture"]))
    mean = lambda v: round(float(np.mean(v)), 2) if v else None  # noqa: E731
    return {"holdout_hours": len(one_model), "mae_1h": mean(one_model), "mae_1h_baseline": mean(one_base),
            "mae_6h": mean(six_model), "mae_6h_baseline": mean(six_base)}


def forecast(readings: list, crop: str) -> dict:
    """24-hour moisture forecast if nobody irrigates, the time the soil reaches the dry limit, and a model card."""
    h = hourly(readings)
    if len(h) < MIN_HOURS:
        return {"ready": False, "hours_of_data": len(h), "needed": MIN_HOURS}
    model = _fit(*_design(h))
    diurnal = _diurnal(h)
    steps = _roll(model, h[-1], h[-2], diurnal, HORIZON, pump=0.0)
    sd = model["resid_sd"]
    points = []
    for i, s in enumerate(steps, 1):
        band = 1.28 * sd * math.sqrt(i)            # grows with the horizon
        points.append({"ts": s["ts"].isoformat() + "Z", "moisture": round(s["moisture"], 1),
                       "low": round(max(s["moisture"] - band, 0), 1), "high": round(min(s["moisture"] + band, 100), 1)})
    dry = control.crop_of(crop)["dry"]
    cross = next((p for p in points if p["moisture"] < dry), None)
    metrics = evaluate(h)
    return {"ready": True, "points": points, "dry_limit": dry,
            "dry_at": cross["ts"] if cross else None, "hours_to_dry": points.index(cross) + 1 if cross else None,
            "card": {"model": "Ridge regression (numpy), one-hour-ahead, rolled forward", "features": FEATURES,
                     "train_hours": len(h), "residual_sd": round(sd, 2), "metrics": metrics,
                     "assumes": "no rain and no irrigation in the next 24 hours; typical day for temperature and humidity"}}


# ---------------- anomaly detection ----------------
FLOOR = {"moisture": 4.0, "temperature": 1.5, "humidity": 6.0}


def anomalies(readings: list, hours: int = 24) -> list[dict]:
    """Range test, stuck test and a causal robust-z spike test (median/MAD of the previous 12 readings)."""
    out: list[dict] = []
    cutoff = readings[-1].ts - timedelta(hours=hours) if readings else None
    for ch in ("moisture", "temperature", "humidity"):
        vals = [getattr(r, ch) for r in readings]
        for i, r in enumerate(readings):
            v = vals[i]
            if r.ts < cutoff:
                continue
            if v is None or not control.valid_reading(ch, v):
                out.append({"ts": r.ts.isoformat() + "Z", "channel": ch, "kind": "out_of_range", "value": v,
                            "message": f"{ch} {v} is outside the possible range"})
                continue
            win = [x for x in vals[max(0, i - 12):i] if x is not None and control.valid_reading(ch, x)]
            if len(win) >= 8:
                med = float(np.median(win))
                mad = float(np.median(np.abs(np.array(win) - med))) * 1.4826
                thr = max(5 * mad, 3 * FLOOR[ch])
                if abs(v - med) > thr:
                    # A glitch jumps away and comes back. A real change (a rain shower, the sun setting) moves and
                    # STAYS there, so look at the next readings: if they stay near this value it is weather, not a fault.
                    after = [x for x in vals[i + 1:i + 4] if x is not None and control.valid_reading(ch, x)]
                    if len(after) >= 2 and abs(float(np.median(after)) - v) <= thr:
                        pass
                    elif len(after) >= 2:
                        out.append({"ts": r.ts.isoformat() + "Z", "channel": ch, "kind": "spike", "value": v,
                                    "message": f"{ch} jumped to {v} for a moment (recent normal about {med:.1f})"})
                        continue
            if (i >= 12 and len(set(vals[i - 12:i + 1])) == 1 and vals[i] is not None
                    and not (i >= 13 and len(set(vals[i - 13:i])) == 1)):      # report once per stuck run
                out.append({"ts": r.ts.isoformat() + "Z", "channel": ch, "kind": "stuck", "value": v,
                            "message": f"{ch} has not changed for an hour (sensor may be stuck)"})
    out.sort(key=lambda a: a["ts"])
    return out[-30:]
