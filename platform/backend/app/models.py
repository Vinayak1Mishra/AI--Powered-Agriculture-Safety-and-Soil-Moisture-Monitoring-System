from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base


class Device(Base):
    """One field node. kind='simulated' is driven by the built-in simulator, 'hardware' by a real ESP32."""
    __tablename__ = "devices"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    zone: Mapped[str] = mapped_column(String(60), default="")
    crop: Mapped[str] = mapped_column(String(20), default="wheat")
    kind: Mapped[str] = mapped_column(String(12), default="hardware")        # simulated | hardware
    key_hash: Mapped[str] = mapped_column(String(64), unique=True)           # sha256 of the device key
    key_hint: Mapped[str] = mapped_column(String(12), default="")            # first characters, for display
    sim_seed: Mapped[int] = mapped_column(Integer, default=0)
    pump_mode: Mapped[str] = mapped_column(String(8), default="auto")        # auto | on | off
    pump_on: Mapped[bool] = mapped_column(Boolean, default=False)            # last commanded pump state
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    last_seen: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Reading(Base):
    __tablename__ = "readings"
    id: Mapped[int] = mapped_column(primary_key=True)
    device_id: Mapped[int] = mapped_column(ForeignKey("devices.id", ondelete="CASCADE"))
    ts: Mapped[datetime] = mapped_column(DateTime)                           # UTC
    moisture: Mapped[float | None] = mapped_column(Float, nullable=True)     # soil moisture, %
    temperature: Mapped[float | None] = mapped_column(Float, nullable=True)  # air, degrees C
    humidity: Mapped[float | None] = mapped_column(Float, nullable=True)     # air, %
    pump: Mapped[int] = mapped_column(Integer, default=0)
    fire: Mapped[int] = mapped_column(Integer, default=0)
    __table_args__ = (UniqueConstraint("device_id", "ts", name="uq_reading_device_ts"),
                      Index("ix_reading_device_ts", "device_id", "ts"))


class Event(Base):
    __tablename__ = "events"
    id: Mapped[int] = mapped_column(primary_key=True)
    device_id: Mapped[int] = mapped_column(ForeignKey("devices.id", ondelete="CASCADE"))
    ts: Mapped[datetime] = mapped_column(DateTime)
    kind: Mapped[str] = mapped_column(String(20))      # fire | intruder | animal | bird | pump | sensor_fault
    severity: Mapped[str] = mapped_column(String(10), default="info")        # info | warn | critical
    message: Mapped[str] = mapped_column(String(240), default="")
    __table_args__ = (UniqueConstraint("device_id", "ts", "kind", name="uq_event_device_ts_kind"),
                      Index("ix_event_ts", "ts"))
