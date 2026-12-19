from datetime import datetime, timedelta
from types import SimpleNamespace

from app.models import Device
from app.services import control, ml, simulator


# ------------------------------------------------------------------ simulator + controller
def _run(seed=11, crop="wheat", days=7):
    dev = Device(id=1, name="x", crop=crop, sim_seed=seed, kind="simulated")
    state = {"m": 40.0, "pump_on": False, "run_min": 0}
    t = datetime(2026, 12, 1)
    rows, events = [], []
    for _ in range(days * 288):
        row, ev = simulator.simulate_step(dev, t, state)
        rows.append(row)
        events += ev
        t += timedelta(minutes=5)
    return rows, events


def test_simulator_is_deterministic():
    a, ea = _run()
    b, eb = _run()
    assert a == b and ea == eb


def test_simulator_values_are_physical_and_controller_follows_the_band():
    rows, events = _run(days=10)
    band = control.crop_of("wheat")
    for r in rows:
        assert 0 <= r["moisture"] <= 100 and -20 < r["temperature"] < 60 and 0 <= r["humidity"] <= 100
    good = [r for r in rows if 3 < r["moisture"] < 90]                  # skip the rare injected sensor glitches
    assert not [r for r in good if band["wet"] <= r["moisture"] <= band["wet"] + 5 and r["pump"] == 1]
    assert any(e["kind"] == "pump" for e in events)                      # it irrigated at least once
    assert sum(r["pump"] for r in rows) * 5 < 10 * 24 * 60 * 0.5          # and never ran for most of the time


def test_controller_rules():
    assert control.decide_pump("wheat", 20, False)[0] == 1
    assert control.decide_pump("wheat", 50, True)[0] == 0
    assert control.decide_pump("wheat", 38, True)[0] == 1          # inside the band: keep the state (hysteresis)
    assert control.decide_pump("wheat", 38, False)[0] == 0
    assert control.decide_pump("wheat", 38, False, "on")[0] == 1   # manual override
    assert control.decide_pump("wheat", 20, True, "off")[0] == 0
    assert control.decide_pump("wheat", 20, True, run_minutes=200)[0] == 0       # fail-safe
    assert control.decide_pump("wheat", 5, False, prev_moisture=40)[0] == 0      # sudden jump = ignored, no irrigation
    assert control.decide_pump("wheat", None, True)[0] == 1
    assert control.decide_pump("wheat", 250, False)[0] == 0


def test_fire_risk_is_monotonic():
    cool = control.fire_risk("wheat", 20, 80, 40)["score"]
    hot = control.fire_risk("wheat", 38, 20, 25)["score"]
    assert cool < hot <= 100
    assert control.fire_risk("wheat", 20, 80, 40, fire_flag=1)["score"] == 100


def test_history_fills_once_and_is_safe_to_repeat(client):
    farm = client.get("/api/farm").json()
    assert len(farm["fields"]) == 3 and all(f["status"]["state"] == "simulated" for f in farm["fields"])
    ids = [f["id"] for f in farm["fields"]]
    for i in ids:
        r = client.get(f"/api/fields/{i}/readings?hours=168").json()
        assert len(r["points"]) > 100
    again = client.get("/api/farm").json()
    n1 = len(client.get(f"/api/fields/{ids[0]}/readings?hours=168").json()["points"])
    assert n1 == len(client.get(f"/api/fields/{ids[0]}/readings?hours=168").json()["points"])   # a repeat adds nothing
    assert all(f["latest"] for f in again["fields"])


# ------------------------------------------------------------------ AI / ML
def test_forecast_and_model_card(client):
    f = client.get("/api/fields/1").json()
    fc = f["forecast"]
    assert fc["ready"] and len(fc["points"]) == 24
    assert all(0 <= p["low"] <= p["moisture"] <= p["high"] <= 100 for p in fc["points"])
    m = fc["card"]["metrics"]
    assert m["holdout_hours"] >= 20 and m["mae_1h"] is not None and m["mae_6h"] is not None
    assert m["mae_1h"] <= m["mae_1h_baseline"] * 1.05                 # not worse than "assume nothing changes"
    assert f["advice"]["headline"] and f["week"]["pump_minutes"] >= 0


def _rows(values, start=datetime(2026, 12, 1)):
    return [SimpleNamespace(ts=start + timedelta(minutes=5 * i), moisture=v, temperature=25.0 + (i % 3) * 0.1,
                            humidity=60.0 + (i % 4) * 0.3, pump=0, fire=0) for i, v in enumerate(values)]


def test_anomaly_detector_finds_spike_range_and_stuck():
    vals = [40.0 - 0.02 * i for i in range(60)]
    vals[30] = 100.0                       # spike
    vals[45] = -5.0                        # impossible
    found = ml.anomalies(_rows(vals))
    kinds = {(a["kind"], a["value"]) for a in found if a["channel"] == "moisture"}
    assert ("spike", 100.0) in kinds and ("out_of_range", -5.0) in kinds
    assert not [a for a in found if a["channel"] == "moisture" and a["value"] not in (100.0, -5.0)]
    stuck = ml.anomalies(_rows([33.3] * 40))
    assert [a for a in stuck if a["kind"] == "stuck" and a["channel"] == "moisture"]


def test_a_real_change_such_as_rain_is_not_called_a_sensor_fault():
    # humidity jumps from 55 to 78 and STAYS there (a shower), then drops back: weather, not a glitch
    rows = _rows([40.0] * 60)
    for i, r in enumerate(rows):
        r.humidity = 78.0 + (i % 3) * 0.4 if 30 <= i < 45 else 55.0 + (i % 3) * 0.4
    assert not [a for a in ml.anomalies(rows) if a["channel"] == "humidity" and a["kind"] == "spike"]
    # one single reading far from its neighbours IS a glitch
    rows[20].humidity = 99.0
    assert [a for a in ml.anomalies(rows) if a["channel"] == "humidity" and a["value"] == 99.0]


def test_forecast_needs_enough_data():
    assert ml.forecast(_rows([40.0] * 20), "wheat")["ready"] is False


# ------------------------------------------------------------------ hardware path (what an ESP32 does)
def test_ingest_needs_a_valid_key(client):
    r = client.post("/api/ingest", json={"moisture": 30}, headers={"X-Device-Key": "nope"})
    assert r.status_code == 401
    assert client.post("/api/ingest", json={"moisture": 30}).status_code == 401


def test_simulated_devices_cannot_be_written_to(client):
    # the simulator keys are random and never shown, so nobody can feed fake data into the demo fields
    assert client.post("/api/ingest", json={"moisture": 1}, headers={"X-Device-Key": "ag_guess"}).status_code == 401


def test_hardware_round_trip(client, hw):
    did, key = hw
    h = {"X-Device-Key": key}
    f0 = client.get(f"/api/fields/{did}").json()
    assert f0["summary"]["status"]["state"] == "waiting"
    r = client.post("/api/ingest", headers=h, json={"moisture": 18.5, "temperature": 31, "humidity": 40}).json()
    assert r["pump"] == 1 and "below" in r["reason"]                    # dry soil: the device is told to switch on
    f1 = client.get(f"/api/fields/{did}").json()
    assert f1["summary"]["status"]["state"] == "live"
    assert f1["summary"]["latest"]["moisture"] == 18.5 and f1["summary"]["latest"]["pump"] == 1
    assert f1["advice"]["level"] in ("info", "warn")
    ev = client.get(f"/api/events?device_id={did}").json()["events"]
    assert any(e["kind"] == "pump" and "ON" in e["message"] for e in ev)


def test_camera_report_makes_events_but_never_blanks_the_sensor_card(client, hw):
    did, key = hw
    h = {"X-Device-Key": key}
    client.post("/api/ingest", headers=h, json={"moisture": 40, "temperature": 28, "humidity": 55})
    r = client.post("/api/ingest", headers=h, json={"source": "vision", "animal": 2, "intruder": 1}).json()
    assert r["source"] == "vision" and r["events"] == 2
    latest = client.get(f"/api/fields/{did}").json()["summary"]["latest"]
    assert latest["moisture"] == 40                                     # the camera did not overwrite the soil reading
    kinds = {e["kind"] for e in client.get(f"/api/events?device_id={did}").json()["events"]}
    assert {"animal", "intruder"} <= kinds
    again = client.post("/api/ingest", headers=h, json={"source": "vision", "animal": 3}).json()
    assert again["events"] == 0                                         # cool-down: no repeat alert within 10 minutes


def test_impossible_values_are_rejected_not_stored(client, hw):
    did, key = hw
    r = client.post("/api/ingest", headers={"X-Device-Key": key}, json={"moisture": 250, "temperature": 25, "humidity": 50}).json()
    assert r["ignored"] == ["moisture"]
    pts = client.get(f"/api/fields/{did}/readings?hours=1").json()["points"]
    assert pts[-1]["moisture"] is None and pts[-1]["temperature"] == 25
    assert any(e["kind"] == "sensor_fault" for e in client.get(f"/api/events?device_id={did}").json()["events"])


def test_fire_alert_is_raised_once_and_sent_to_telegram(client, hw, monkeypatch):
    from app.services import ingest as ing
    sent = []
    monkeypatch.setattr(ing, "telegram", lambda t: sent.append(t) or True)
    did, key = hw
    h = {"X-Device-Key": key}
    for _ in range(3):
        client.post("/api/ingest", headers=h, json={"moisture": 40, "temperature": 45, "humidity": 15, "fire": 1})
    fires = [e for e in client.get(f"/api/events?device_id={did}").json()["events"] if e["kind"] == "fire"]
    assert len(fires) == 1 and fires[0]["severity"] == "critical" and len(sent) == 1
    assert client.get(f"/api/fields/{did}").json()["advice"]["level"] == "critical"


def test_pump_override_and_failsafe(client, hw, admin):
    did, key = hw
    h = {"X-Device-Key": key}
    assert client.post(f"/api/admin/devices/{did}/pump-mode", json={"mode": "on"}).status_code in (401, 403)
    assert client.post(f"/api/admin/devices/{did}/pump-mode", headers=admin, json={"mode": "on"}).status_code == 200
    assert client.post("/api/ingest", headers=h, json={"moisture": 60, "temperature": 25, "humidity": 50}).json()["pump"] == 1
    client.post(f"/api/admin/devices/{did}/pump-mode", headers=admin, json={"mode": "off"})
    assert client.post("/api/ingest", headers=h, json={"moisture": 10, "temperature": 25, "humidity": 50}).json()["pump"] == 0
    assert client.post(f"/api/admin/devices/{did}/pump-mode", headers=admin, json={"mode": "bogus"}).status_code == 422


def test_legacy_scripts_still_work(client, hw):
    """The original detect.py / ESP32 code calls /update/<type>/<value>; only SERVER_URL changes."""
    did, key = hw
    base = f"/api/k/{key}"
    for kind, v in (("moisture", "22"), ("temperature", "30"), ("humidity", "45"), ("fire", "0"), ("animal", "1")):
        assert client.get(f"{base}/update/{kind}/{v}").text == '"OK"'
    d = client.get(f"{base}/data").json()
    assert d["moisture"] == "22.0" and d["temperature"] == "30.0" and d["humidity"] == "45.0" and d["pump"] == "1"
    assert any(e["kind"] == "animal" for e in client.get(f"/api/events?device_id={did}").json()["events"])
    assert client.get("/api/k/wrong/data").status_code == 401


def test_sandbox_is_a_dry_run(client):
    before = client.get("/api/events?limit=200").json()["events"]
    r = client.post("/api/sandbox/ingest", json={"crop": "tomato", "moisture": 30, "temperature": 35, "humidity": 30}).json()
    assert r["accepted"] and r["reply_to_device"]["pump"] == 1 and r["fire_risk"]["score"] > 40
    bad = client.post("/api/sandbox/ingest", json={"crop": "wheat", "moisture": 140}).json()
    assert bad["accepted"] is False
    assert client.post("/api/sandbox/ingest", json={"crop": "nope"}).status_code == 422
    assert client.get("/api/events?limit=200").json()["events"] == before


# ------------------------------------------------------------------ admin
def test_admin_needs_the_password(client):
    assert client.post("/api/admin/login", json={"password": "wrong"}).status_code == 401
    assert client.post("/api/admin/devices", json={"name": "x", "crop": "wheat"}).status_code == 401
    r = client.post("/api/admin/devices", headers={"Authorization": "Bearer junk"}, json={"name": "x"})
    assert r.status_code == 401


def test_device_key_is_shown_once_and_stored_hashed(client, admin):
    r = client.post("/api/admin/devices", headers=admin, json={"name": "Hash check", "crop": "rice"}).json()
    key = r["key"]
    assert key.startswith("ag_") and len(key) > 25
    from app.database import SessionLocal
    from sqlalchemy import select
    with SessionLocal() as db:
        dev = db.scalars(select(Device).where(Device.id == r["device"]["id"])).one()
        assert key not in (dev.key_hash, dev.key_hint) and len(dev.key_hash) == 64
    assert key not in client.get("/api/farm").text
    assert client.post("/api/admin/devices", headers=admin, json={"name": "x", "crop": "bogus"}).status_code == 422


def test_health_and_docs(client):
    h = client.get("/api/health").json()
    assert h["status"] == "ok" and h["admin_enabled"] is True and h["database"] == "SQLite"
    assert client.get("/api/openapi.json").status_code == 200
    assert "wheat" in client.get("/api/crops").json()
