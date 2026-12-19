"""Settings, all from environment variables (nothing secret is stored in the code)."""
import hashlib
import os
import secrets
import tempfile


def _flag(name: str, default: bool) -> bool:
    v = os.getenv(name)
    return default if v is None else v.strip().lower() in ("1", "true", "yes", "on")


IS_VERCEL = bool(os.getenv("VERCEL"))

_db = os.getenv("DATABASE_URL") or os.getenv("POSTGRES_URL") or ""
if _db.startswith("postgres://"):
    _db = "postgresql://" + _db[len("postgres://"):]
if not _db:
    # Without a database: a local file, or a temporary file on Vercel. The simulator rebuilds the same history
    # after a restart, so the demo still works. Real hardware readings need a real database (Neon).
    _path = os.path.join(tempfile.gettempdir(), "agrisense.db") if IS_VERCEL else os.path.abspath("agrisense.db")
    _db = f"sqlite:///{_path}"
DATABASE_URL = _db
IS_POSTGRES = DATABASE_URL.startswith("postgresql")

ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "")
SECRET_KEY = os.getenv("SECRET_KEY") or (
    hashlib.sha256(("agrisense|" + ADMIN_PASSWORD).encode()).hexdigest() if ADMIN_PASSWORD else secrets.token_hex(32))

SEED_DEMO = _flag("SEED_DEMO", True)          # three simulated fields, so the dashboard is never empty
STEP_MINUTES = 5                               # one stored reading every 5 minutes
HISTORY_DAYS = int(os.getenv("HISTORY_DAYS", "7"))
OFFLINE_AFTER_MIN = int(os.getenv("OFFLINE_AFTER_MIN", "15"))   # hardware silent for this long = offline
SIM_UTC_OFFSET_H = float(os.getenv("SIM_UTC_OFFSET_H", "5.5"))  # local time for the simulator's day/night (India)
MAX_PUMP_RUN_MIN = int(os.getenv("MAX_PUMP_RUN_MIN", "120"))    # fail-safe: pump never runs longer than this

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")

CORS_ORIGINS = [o for o in os.getenv("CORS_ORIGINS", "*").split(",") if o]
