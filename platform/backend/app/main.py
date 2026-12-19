"""AgriSense API. The same file runs locally (uvicorn) and on Vercel (api/index.py imports `app`)."""
import logging
import threading
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from . import config, models  # noqa: F401  (models registers the tables)
from .database import Base, SessionLocal, engine
from .routes import router
from .seed import seed

log = logging.getLogger("agrisense")
_ready = threading.Event()
_ready_lock = threading.Lock()
_ADVISORY_KEY = 818181          # several cold instances may start at once: only one may create tables / seed


def prepare_database():
    with engine.begin() as conn:
        if config.IS_POSTGRES:
            conn.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": _ADVISORY_KEY})
        Base.metadata.create_all(conn)
        if config.SEED_DEMO:
            db = SessionLocal(bind=conn)
            try:
                seed(db)
            finally:
                db.close()


def ensure_ready():
    if _ready.is_set():
        return
    with _ready_lock:
        if not _ready.is_set():
            prepare_database()
            _ready.set()


@asynccontextmanager
async def lifespan(_: FastAPI):
    if not config.IS_VERCEL:
        ensure_ready()
    yield


app = FastAPI(title="AgriSense IoT API", version="1.0.0", lifespan=lifespan, docs_url="/api/docs", redoc_url=None,
              openapi_url="/api/openapi.json",
              description="Soil moisture and field safety: ingest from ESP32 nodes (or the built-in simulator), "
                          "AI forecast, irrigation control, anomaly detection and alerts.")
app.add_middleware(CORSMiddleware, allow_origins=config.CORS_ORIGINS, allow_methods=["*"], allow_headers=["*"])


@app.middleware("http")
async def database_ready(request: Request, call_next):
    if not _ready.is_set() and request.url.path.startswith("/api") and request.url.path not in ("/api/docs", "/api/openapi.json"):
        try:
            await run_in_threadpool(ensure_ready)
        except Exception as exc:  # noqa: BLE001
            log.exception("database not ready")
            return JSONResponse({"detail": "The database is not reachable yet. On Vercel, add a Neon Postgres database "
                                           "under Storage and redeploy.", "error": type(exc).__name__}, status_code=503)
    return await call_next(request)


api = APIRouter(prefix="/api")
api.include_router(router)
app.include_router(api)
