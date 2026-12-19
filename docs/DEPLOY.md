# Deploy on Vercel

1. Push this repository to GitHub.
2. Vercel -> **Add New -> Project** -> import the repository.
3. **Root Directory: `platform`**. Leave the framework as Vite; `platform/vercel.json` sets the build.
4. Environment variables: `ADMIN_PASSWORD` (a long password). Optional: `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`.
5. **Deploy.** The demo fields work immediately.
6. **Storage -> Create -> Neon (Postgres)** -> connect to the project (adds `DATABASE_URL`) -> **Redeploy**.
   Without Neon the database is a temporary file: fine for the simulated demo, not for real hardware readings.
7. Open `/api/health`. It should say `"database":"PostgreSQL"`.

## Run locally

```bash
cd platform/backend
pip install -r requirements.txt
ADMIN_PASSWORD=dev uvicorn app.main:app --port 8000      # API + docs at http://localhost:8000/api/docs

cd ../frontend && npm ci && npm run dev                  # dashboard at http://localhost:5173
```

Tests: `cd platform/backend && pytest` and `cd edge/raspberry-pi && pytest`.
