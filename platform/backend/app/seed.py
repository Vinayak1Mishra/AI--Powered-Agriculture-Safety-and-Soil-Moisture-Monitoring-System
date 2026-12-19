"""Three simulated field nodes so the dashboard is alive before any hardware exists."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Device
from .security import hash_key, new_device_key

DEMO = [
    {"name": "Field A", "zone": "North plot", "crop": "wheat", "sim_seed": 11},
    {"name": "Field B", "zone": "Polyhouse", "crop": "tomato", "sim_seed": 22},
    {"name": "Field C", "zone": "East plot", "crop": "maize", "sim_seed": 33},
]


def seed(db: Session) -> None:
    if db.scalars(select(Device.id).where(Device.kind == "simulated").limit(1)).first():
        return
    for d in DEMO:
        db.add(Device(kind="simulated", key_hash=hash_key(new_device_key()), key_hint="(sim)", **d))
    db.commit()
