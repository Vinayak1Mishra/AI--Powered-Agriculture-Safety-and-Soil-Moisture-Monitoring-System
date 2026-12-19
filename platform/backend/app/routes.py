"""All HTTP routes. Public read-only API for the dashboard, key-protected ingest for hardware, password-protected admin."""
from __future__ import annotations

import time
from collections import defaultdict, deque

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import config, security
from .database import get_db
from .models import Device
from .services import control, insights, ml
from .services import ingest as ingest_service
from .services import simulator, store

router = APIRouter()

# ---- a very small per-IP rate limit for the public write-ish endpoints (serverless-friendly, best effort) ----
_hits: dict[str, deque] = defaultdict(deque)


def rate_limit(request: Request, scope: str, limit: int = 60, window: int = 60) -> None:
    ip = (request.headers.get("x-forwarded-for") or (request.client.host if request.client else "?")).split(",")[0].strip()
    q, now = _hits[f"{scope}|{ip}"], time.time()
    while q and q[0] < now - window:
        q.popleft()
    if len(q) >= limit:
        raise HTTPException(429, "Too many requests. Wait a moment.")
    q.append(now)


def _device(db: Session, device_id: int) -> Device:
    dev = db.get(Device, device_id)
    if not dev:
        raise HTTPException(404, "Unknown field.")
    return dev


# ======================= public: dashboard data =======================
@router.get("/health")
def health():
    return {"status": "ok", "database": "PostgreSQL" if config.IS_POSTGRES else "SQLite",
            "database_is_temporary": config.IS_VERCEL and not config.IS_POSTGRES, "vercel": config.IS_VERCEL,
            "admin_enabled": security.admin_enabled(), "telegram_alerts": bool(config.TELEGRAM_BOT_TOKEN), "version": "1.0.0"}


@router.get("/crops")
def crops():
    return {k: {"label": v["label"], "dry": v["dry"], "wet": v["wet"]} for k, v in control.CROPS.items()}


@router.get("/farm")
def farm(db: Session = Depends(get_db)):
    devices = db.scalars(select(Device).order_by(Device.id)).all()
    cards = [insights.summary(db, d) for d in devices]
    return {"fields": cards,
            "totals": {"fields": len(cards), "pumps_on": sum(1 for c in cards if c["latest"] and c["latest"]["pump"]),
                       "alerts_24h": sum(c["alerts_24h"] for c in cards),
                       "hardware": sum(1 for c in cards if c["kind"] == "hardware"),
                       "simulated": sum(1 for c in cards if c["kind"] == "simulated")},
            "events": insights.events_for(db, None, 25)}


@router.get("/fields/{device_id}")
def field(device_id: int, db: Session = Depends(get_db)):
    return insights.detail(db, _device(db, device_id))


@router.get("/fields/{device_id}/readings")
def readings(device_id: int, hours: int = Query(24, ge=1, le=168), db: Session = Depends(get_db)):
    dev = _device(db, device_id)
    if dev.kind == "simulated":
        simulator.ensure_history(db, dev)
    return {"hours": hours, "points": insights.downsample(insights.readings_since(db, dev, hours))}


@router.get("/fields/{device_id}/anomalies")
def field_anomalies(device_id: int, db: Session = Depends(get_db)):
    dev = _device(db, device_id)
    rows = insights.readings_since(db, dev, config.HISTORY_DAYS * 24)
    return {"anomalies": ml.anomalies(rows, 48)}


@router.get("/events")
def events(device_id: int | None = None, limit: int = Query(40, ge=1, le=200), db: Session = Depends(get_db)):
    return {"events": insights.events_for(db, device_id, limit)}


# ======================= hardware: ingest =======================
class IngestIn(BaseModel):
    moisture: float | None = None
    temperature: float | None = None
    humidity: float | None = None
    fire: int | bool | None = 0
    intruder: int | bool | None = 0
    animal: int | None = 0
    bird: int | None = 0
    source: str | None = Field(default=None, description='"vision" for the camera program: events only, no sensor row')


def _by_key(db: Session, key: str) -> Device:
    dev = db.scalars(select(Device).where(Device.key_hash == security.hash_key(key.strip()))).first() if key else None
    if not dev or dev.kind == "simulated":
        raise HTTPException(401, "Unknown device key.")
    return dev


@router.post("/ingest")
def ingest(body: IngestIn, request: Request, x_device_key: str = Header(default=""), db: Session = Depends(get_db)):
    """The ESP32 calls this about once a minute. The reply carries the pump command to follow."""
    rate_limit(request, "ingest", limit=120)
    dev = _by_key(db, x_device_key)
    return ingest_service.ingest(db, dev, body.model_dump())


@router.get("/k/{key}/update/{kind}/{value}")
def legacy_update(key: str, kind: str, value: str, request: Request, db: Session = Depends(get_db)):
    """Compatibility with the original scripts: they call  <SERVER_URL>/update/<type>/<value>.
    Set SERVER_URL to  https://YOUR-SITE/api/k/YOUR_DEVICE_KEY  and nothing else in those scripts has to change."""
    rate_limit(request, "legacy", limit=240)
    dev = _by_key(db, key)
    allowed = {"moisture", "temperature", "humidity", "fire", "intruder", "animal", "bird", "pump"}
    if kind not in allowed:
        return "IGNORED"
    last = insights.latest(db, dev)
    payload = {"moisture": last.moisture if last else None, "temperature": last.temperature if last else None,
               "humidity": last.humidity if last else None}
    if kind == "pump":
        return "OK"                                  # the server decides the pump itself
    payload[kind] = value
    ingest_service.ingest(db, dev, payload)
    return "OK"


@router.get("/k/{key}/data")
def legacy_data(key: str, db: Session = Depends(get_db)):
    """The old /data format (every value a string), for scripts that read it back."""
    dev = _by_key(db, key)
    r = insights.latest(db, dev)
    s = lambda v: "0" if v is None else str(v)  # noqa: E731
    return {"animal": "0", "bird": "0", "fire": s(r.fire if r else 0), "moisture": s(r.moisture if r else 0),
            "intruder": "0", "temperature": s(r.temperature if r else 0), "humidity": s(r.humidity if r else 0),
            "pump": s(r.pump if r else 0)}


# ======================= sandbox: try the decision logic without storing anything =======================
class SandboxIn(BaseModel):
    crop: str = "wheat"
    moisture: float | None = Field(default=40, description="soil moisture %")
    temperature: float | None = 28
    humidity: float | None = 55
    fire: int = 0
    pump_on: bool = False
    previous_moisture: float | None = None


@router.post("/sandbox/ingest")
def sandbox(body: SandboxIn, request: Request):
    """A dry run of what happens when hardware reports in. Nothing is stored. Lets anyone see the contract."""
    rate_limit(request, "sandbox", limit=60)
    if body.crop not in control.CROPS:
        raise HTTPException(422, "Unknown crop.")
    checks = {ch: (None if getattr(body, ch) is None else control.valid_reading(ch, getattr(body, ch)))
              for ch in ("moisture", "temperature", "humidity")}
    pump, reason = control.decide_pump(body.crop, body.moisture, body.pump_on, "auto", 0, body.previous_moisture)
    return {"accepted": all(v is not False for v in checks.values()), "range_check": checks,
            "reply_to_device": {"ok": True, "pump": pump, "reason": reason, "next_report_in_s": 60},
            "fire_risk": control.fire_risk(body.crop, body.temperature, body.humidity, body.moisture, body.fire),
            "would_store_alert": "fire" if body.fire else None}


# ======================= admin: register hardware =======================
class LoginIn(BaseModel):
    password: str


class DeviceIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    zone: str = Field(default="", max_length=60)
    crop: str = "wheat"


class ModeIn(BaseModel):
    mode: str


@router.post("/admin/login")
def admin_login(body: LoginIn, request: Request):
    rate_limit(request, "login", limit=10)
    if not security.admin_enabled():
        raise HTTPException(503, "Admin is switched off. Set the ADMIN_PASSWORD environment variable to turn it on.")
    if not security.check_admin_password(body.password):
        raise HTTPException(401, "Wrong password.")
    return {"token": security.make_admin_token()}


@router.post("/admin/devices", dependencies=[Depends(security.require_admin)])
def admin_add_device(body: DeviceIn, db: Session = Depends(get_db)):
    if body.crop not in control.CROPS:
        raise HTTPException(422, "Unknown crop.")
    key = security.new_device_key()
    dev = Device(name=body.name.strip(), zone=body.zone.strip(), crop=body.crop, kind="hardware",
                 key_hash=security.hash_key(key), key_hint=key[:7])
    db.add(dev)
    db.commit()
    return {"device": {"id": dev.id, "name": dev.name}, "key": key,
            "note": "Copy this key now. It is stored hashed and cannot be shown again."}


@router.post("/admin/devices/{device_id}/pump-mode", dependencies=[Depends(security.require_admin)])
def admin_pump_mode(device_id: int, body: ModeIn, db: Session = Depends(get_db)):
    if body.mode not in ("auto", "on", "off"):
        raise HTTPException(422, "Mode must be auto, on or off.")
    dev = _device(db, device_id)
    dev.pump_mode = body.mode
    db.commit()
    return {"ok": True, "mode": dev.pump_mode,
            "note": "Applies to the next reading." if dev.kind == "hardware" else "The simulator always runs in auto."}
