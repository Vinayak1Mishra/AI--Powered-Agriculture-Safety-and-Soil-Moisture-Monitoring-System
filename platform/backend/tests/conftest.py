import os
import sys
import tempfile
from pathlib import Path

_tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"
os.environ["ADMIN_PASSWORD"] = "test-admin-pass"
os.environ["SEED_DEMO"] = "true"
os.environ.pop("VERCEL", None)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="session")
def admin(client):
    token = client.post("/api/admin/login", json={"password": "test-admin-pass"}).json()["token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def hw(client, admin):
    """A fresh hardware node: returns (device_id, key)."""
    r = client.post("/api/admin/devices", headers=admin, json={"name": "Test node", "zone": "T", "crop": "wheat"})
    assert r.status_code == 200, r.text
    return r.json()["device"]["id"], r.json()["key"]
