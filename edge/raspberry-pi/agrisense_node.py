#!/usr/bin/env python3
"""AgriSense field node for Raspberry Pi.

Reads soil moisture (capacitive sensor through an ADS1115, because a Pi has no analog input), air temperature and
humidity (DHT22) and a flame sensor, posts them to the AgriSense API once a minute and switches the pump relay the way
the server's reply says.

    python3 agrisense_node.py --simulate     # no sensors needed: invented but realistic readings
    python3 agrisense_node.py                # real sensors

Safety: the pump is OFF at start, goes OFF if the server has not answered for FAILSAFE_MIN minutes and never runs longer
than MAX_PUMP_RUN_MIN minutes in one go, whatever the server says.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path


def load_env(path: str = ".env") -> None:
    """Tiny .env reader (no extra package). Real environment variables win."""
    p = Path(path)
    if not p.is_file():
        return
    for line in p.read_text().splitlines():
        line = line.split("#", 1)[0].strip()
        if "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


class Config:
    def __init__(self) -> None:
        g = os.environ.get
        self.url = (g("AGRISENSE_URL", "") or "").rstrip("/")
        self.key = g("AGRISENSE_KEY", "")
        self.interval = float(g("REPORT_INTERVAL_S", "60"))
        self.failsafe_min = float(g("FAILSAFE_MIN", "10"))
        self.max_pump_min = float(g("MAX_PUMP_RUN_MIN", "120"))
        self.v_dry = float(g("SOIL_V_DRY", "2.60"))
        self.v_wet = float(g("SOIL_V_WET", "1.20"))
        self.dht_gpio, self.flame_gpio, self.relay_gpio = int(g("DHT_GPIO", "4")), int(g("FLAME_GPIO", "17")), int(g("RELAY_GPIO", "27"))


# ------------------------------------------------------------------ pure helpers (unit-tested)
def soil_percent(volts: float | None, v_dry: float, v_wet: float) -> float | None:
    """Sensor voltage to 0-100 %. A floating or shorted input (near 0 V or at the supply) is a fault: return None."""
    if volts is None or volts < 0.10 or volts > 3.25:
        return None
    pct = (volts - v_dry) * 100.0 / (v_wet - v_dry)
    return round(min(max(pct, 0.0), 100.0), 1)


def build_payload(moisture=None, temperature=None, humidity=None, fire=0) -> dict:
    """Leave out what could not be read: the server then keeps the pump as it is instead of acting on a bad number."""
    p: dict = {}
    for k, v in (("moisture", moisture), ("temperature", temperature), ("humidity", humidity)):
        if v is not None and not (isinstance(v, float) and math.isnan(v)):
            p[k] = round(float(v), 1)
    p["fire"] = int(bool(fire))
    return p


def failsafe_reason(pump_on: bool, now: float, last_ok: float, pump_started: float, failsafe_min: float, max_run_min: float) -> str | None:
    """Return why the pump must be switched off right now, or None."""
    if not pump_on:
        return None
    if now - last_ok > failsafe_min * 60:
        return f"no answer from the server for {failsafe_min:g} min"
    if now - pump_started > max_run_min * 60:
        return f"run limit of {max_run_min:g} min reached"
    return None


def post_json(url: str, key: str, payload: dict, timeout: float = 8.0) -> tuple[int, dict]:
    req = urllib.request.Request(f"{url}/api/ingest", data=json.dumps(payload).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "X-Device-Key": key})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"{}")
        except Exception:  # noqa: BLE001
            return e.code, {}
    except Exception as e:  # noqa: BLE001  (no network, DNS, timeout)
        return 0, {"error": type(e).__name__}


# ------------------------------------------------------------------ sensors
class SimSensors:
    """No hardware: a slow day/night wave, evaporation, and irrigation while the pump is on."""

    def __init__(self) -> None:
        self.m, self.pump_on, self.t0 = 40.0, False, time.time()

    def read(self) -> dict:
        hours = (time.time() - self.t0) / 3600
        self.m = min(max(self.m + (0.9 if self.pump_on else -0.15), 8.0), 90.0)
        temp = 26 + 6 * math.sin(hours * 2 * math.pi / 24)
        return build_payload(self.m, temp, 58 - 2.4 * (temp - 26), 0)


class HardwareSensors:
    def __init__(self, cfg: Config) -> None:
        try:
            import adafruit_dht
            import adafruit_ads1x15.ads1115 as ADS
            import board
            import busio
            from adafruit_ads1x15.analog_in import AnalogIn
            from gpiozero import DigitalInputDevice
        except ImportError as e:
            sys.exit(f"Missing library for real sensors: {e.name}. Run: pip install -r requirements.txt   (or use --simulate)")
        self.cfg = cfg
        self.dht = adafruit_dht.DHT22(getattr(board, f"D{cfg.dht_gpio}"))
        self.soil = AnalogIn(ADS.ADS1115(busio.I2C(board.SCL, board.SDA)), ADS.P0)
        self.flame = DigitalInputDevice(cfg.flame_gpio, pull_up=True)

    def read(self) -> dict:
        temp = hum = None
        try:
            temp, hum = self.dht.temperature, self.dht.humidity       # the DHT22 often fails one read in a few: skip it
        except RuntimeError:
            pass
        volts = sum(self.soil.voltage for _ in range(8)) / 8
        return build_payload(soil_percent(volts, self.cfg.v_dry, self.cfg.v_wet), temp, hum, fire=not self.flame.value)


class Pump:
    def __init__(self, cfg: Config, simulate: bool) -> None:
        self.on, self.started = False, 0.0
        self.dev = None
        if not simulate:
            from gpiozero import OutputDevice
            self.dev = OutputDevice(cfg.relay_gpio, active_high=False, initial_value=False)   # relay modules are active LOW

    def set(self, on: bool, why: str = "") -> None:
        if on == self.on:
            return
        self.on = on
        if on:
            self.started = time.time()
        if self.dev:
            self.dev.on() if on else self.dev.off()
        print(f"[pump] {'ON' if on else 'OFF'} {why}".strip(), flush=True)


# ------------------------------------------------------------------ main loop
def main() -> None:
    ap = argparse.ArgumentParser(description="AgriSense Raspberry Pi field node")
    ap.add_argument("--simulate", action="store_true", help="no sensors or relay: invented readings, pump changes are only printed")
    ap.add_argument("--once", action="store_true", help="send one reading and exit")
    ap.add_argument("--env", default=".env")
    a = ap.parse_args()
    load_env(a.env)
    cfg = Config()
    if not cfg.url or not cfg.key:
        sys.exit("Set AGRISENSE_URL and AGRISENSE_KEY in .env (the key comes from the Admin page of your site).")
    sensors = SimSensors() if a.simulate else HardwareSensors(cfg)
    pump = Pump(cfg, a.simulate)
    last_ok = time.time()
    print(f"AgriSense node -> {cfg.url}  ({'simulated sensors' if a.simulate else 'real sensors'})", flush=True)
    while True:
        payload = sensors.read()
        status, reply = post_json(cfg.url, cfg.key, payload)
        print(f"[api] {payload} -> {status} {reply.get('reason', reply.get('error', reply.get('detail', '')))}", flush=True)
        if status == 200:
            last_ok = time.time()
            pump.set(bool(reply.get("pump")), f"({reply.get('reason', '')})")
        elif status == 401:
            sys.exit("The server does not know this device key. Register the node on the Admin page and copy the key again.")
        why = failsafe_reason(pump.on, time.time(), last_ok, pump.started, cfg.failsafe_min, cfg.max_pump_min)
        if why:
            pump.set(False, f"(fail-safe: {why})")
        if isinstance(sensors, SimSensors):
            sensors.pump_on = pump.on
        if a.once:
            return
        wait = min(max(float(reply.get("next_report_in_s", cfg.interval)), 10.0), 600.0) if status == 200 else cfg.interval
        time.sleep(wait)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nstopped", flush=True)
