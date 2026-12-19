"""Crop profiles and the decision rules used by BOTH the simulator and real hardware.

Because the simulator calls exactly these functions, a field node that gets real sensors later behaves the same way.
"""
from __future__ import annotations

from .. import config

# dry = start irrigating below this soil moisture (%), wet = stop at or above it. Typical volumetric ranges;
# calibrate your own sensor (see docs in the Connect page) and adjust here.
CROPS: dict[str, dict] = {
    "wheat":     {"label": "Wheat",     "dry": 30, "wet": 45},
    "rice":      {"label": "Rice",      "dry": 55, "wet": 75},
    "maize":     {"label": "Maize",     "dry": 35, "wet": 52},
    "tomato":    {"label": "Tomato",    "dry": 40, "wet": 58},
    "sugarcane": {"label": "Sugarcane", "dry": 40, "wet": 60},
    "cotton":    {"label": "Cotton",    "dry": 30, "wet": 48},
}

LIMITS = {"moisture": (0.0, 100.0), "temperature": (-20.0, 70.0), "humidity": (0.0, 100.0)}


def crop_of(name: str) -> dict:
    return CROPS.get(name, CROPS["wheat"])


def valid_reading(channel: str, value) -> bool:
    if value is None:
        return False
    lo, hi = LIMITS[channel]
    return lo <= value <= hi


def decide_pump(crop: str, moisture: float | None, pump_on: bool, mode: str = "auto",
                run_minutes: float = 0.0, prev_moisture: float | None = None) -> tuple[int, str]:
    """Return (pump 0/1, reason). Hysteresis: on below `dry`, off at `wet`, otherwise keep the state."""
    if mode == "on":
        return 1, "manual override: pump forced ON"
    if mode == "off":
        return 0, "manual override: pump forced OFF"
    if pump_on and run_minutes >= config.MAX_PUMP_RUN_MIN:
        return 0, f"fail-safe: pump ran {int(run_minutes)} min, switched off"
    if moisture is None or not valid_reading("moisture", moisture):
        return int(pump_on), "no valid moisture reading, keeping the pump as it is"
    if prev_moisture is not None and abs(moisture - prev_moisture) > 25:
        return int(pump_on), "ignored a sudden jump in soil moisture (possible sensor fault), keeping the pump as it is"
    c = crop_of(crop)
    if moisture < c["dry"]:
        return 1, f"soil {moisture:.0f}% is below the {c['label']} band ({c['dry']}-{c['wet']}%)"
    if moisture >= c["wet"]:
        return 0, f"soil {moisture:.0f}% reached the top of the {c['label']} band ({c['wet']}%)"
    return int(pump_on), "soil inside the target band"


def fire_risk(crop: str, temperature: float | None, humidity: float | None, moisture: float | None,
              fire_flag: int = 0) -> dict:
    """A transparent 0-100 fire-weather index (rule-based, not learned): hot + dry air + dry soil = higher risk."""
    if fire_flag:
        return {"score": 100, "level": "fire detected"}
    if temperature is None or humidity is None:
        return {"score": None, "level": "unknown"}
    t = min(max((temperature - 15) / 25, 0), 1)
    h = min(max((70 - humidity) / 55, 0), 1)
    s = 0.0 if moisture is None else min(max(1 - moisture / crop_of(crop)["wet"], 0), 1)
    score = round(100 * (0.40 * t + 0.35 * h + 0.25 * s))
    level = "low" if score < 25 else "moderate" if score < 50 else "high" if score < 75 else "extreme"
    return {"score": score, "level": level}


def pump_event(pump: int, reason: str) -> tuple[str, str]:
    return ("info", f"Pump {'ON' if pump else 'OFF'}: {reason}")
