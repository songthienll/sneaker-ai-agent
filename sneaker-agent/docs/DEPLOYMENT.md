# Deployment Guide

Frontend → **Vercel** (Vite + React static SPA)
Backend → **Railway** (FastAPI + SQLite or Postgres, Docker)

## Prerequisites

- GitHub repo with both `sneaker-agent/` and `sneaker-frontend/` directories pushed
- Vercel account ([vercel.com](https://vercel.com))
- Railway account ([railway.app](https://railway.app))
- API keys: `GOOGLE_API_KEY` (Gemini), `GROQ_API_KEY` (Groq)

---

## 1. Backend → Railway

### One-time setup

1. **Create a new Railway project** → "Deploy from GitHub repo" → pick this repo.
2. **Set the root directory** to `sneaker-agent/` in service settings.
3. Railway auto-detects the `Dockerfile`. No build config needed.
4. **Set environment variables** under the service:

| Variable | Value | Notes |
|---|---|---|
| `GOOGLE_API_KEY` | your Gemini key | Required |
| `GROQ_API_KEY` | your Groq key | Required |
| `FRONTEND_ORIGIN` | `https://your-app.vercel.app` | Required for CORS — append your Vercel URL after deploy |
| `APP_ENV` | `production` | Optional |
| `LOG_LEVEL` | `INFO` | Optional |
| `AUTO_SEED` | `true` | Auto-populates demo data on first boot when DB is empty |

5. **Persistent volume for SQLite** — under the service: Settings → Volumes → New Volume:
   - Mount path: `/app/data`
   - This survives restarts. The default `DATABASE_URL=sqlite+aiosqlite:///./data/sneaker_agent.db` writes here.

6. **Or use Postgres** (recommended for >1 concurrent user):
   - Click "+ New" → Database → Postgres
   - Copy the `DATABASE_URL` Railway exposes
   - Convert format: `postgresql://...` → `postgresql+asyncpg://...`
   - Add to backend env vars
   - Add `asyncpg` to `pyproject.toml` deps and rebuild

7. **Deploy**. Railway gives you a URL like `https://sneaker-agent.up.railway.app`. Verify:
   ```bash
   curl https://sneaker-agent.up.railway.app/health
   # → {"status":"ok",...}
   ```

### Local Docker test (optional)

```bash
cd sneaker-agent
docker build -t sneaker .
docker run --env-file .env -p 8000:8000 sneaker
curl http://localhost:8000/health
```

---

## 2. Frontend → Vercel

### One-time setup

1. **Import project** on Vercel → pick this repo.
2. **Configure**:
   - Root Directory: `sneaker-frontend/`
   - Framework: Vite (auto-detected)
   - Build Command: `npm run build` (auto)
   - Output Directory: `dist` (auto)
3. **Environment variable**:

| Variable | Value |
|---|---|
| `VITE_API_BASE_URL` | `https://sneaker-agent.up.railway.app` (your Railway URL) |

4. **Deploy**. Verify:
   - Open the Vercel URL — sidebar should show "Backend connected" green dot.
   - Open browser devtools → Network tab → click any tab → requests should go to your Railway URL with HTTP 200.

5. **CORS loop-back**: copy the Vercel URL and add it to Railway's `FRONTEND_ORIGIN` env var. Redeploy backend.

---

## 3. Smoke test checklist

After both are deployed, hit each tab in the browser:

| Tab | Expected |
|---|---|
| QC | Upload an image → real Gemini call → findings render |
| Order | Click sample → Extract → real Groq call → 8-field grid populates |
| Report | Auto-loads → metric cards filled, donut/bar/markdown render |
| Architecture | Hand-drawn SVG flow renders (no API call) |

---

## Cost expectations

- **Vercel**: Free tier covers personal demos. Bandwidth is the only concern.
- **Railway**: $5/mo Starter or pay-per-use ~$0.01/hr for the FastAPI container + ~$0.25/mo for the volume. Hobby plan free trial works for the demo.
- **Gemini**: Free 1500 req/day on `gemini-2.5-flash`.
- **Groq**: Free 1000 req/day on `llama-3.3-70b-versatile`.

Total live demo cost: **$0–$5/mo**.

---

## Troubleshooting

**CORS errors in browser console** — `FRONTEND_ORIGIN` env var on Railway doesn't match the actual Vercel URL. Check exact origin (`https://app-xxx.vercel.app` vs `https://app.vercel.app`).

**"Backend offline" banner stuck** — frontend can't reach `VITE_API_BASE_URL`. Check Railway service is up; ensure the URL has no trailing slash.

**`pip install -e .` fails on Railway build** — confirm `pyproject.toml` has the `[tool.setuptools] packages = ["app"]` block.

**Reports / admin endpoints return empty** — `AUTO_SEED` didn't fire. Either:
- Set `AUTO_SEED=true` and restart, or
- One-shot from Railway shell: `python -m app.db.seed`

**SQLite `database is locked`** — switch to Postgres (Railway adds it in two clicks).
