# AGENTS.md — Yoma Admin Portal Conversation Analytics Dashboard

## Project Overview

This project is an interactive conversation analytics dashboard visually modeled after the **Yoma Admin Portal**, powered by a live end-to-end data pipeline:

`Data Simulation (APScheduler) -> PostgreSQL Database -> FastAPI Data Service -> React + Chart.js Dashboard`

## Architecture & File Map

### Backend (`backend/`)
- `backend/requirements.txt` — Python dependencies (`fastapi`, `uvicorn`, `sqlalchemy`, `psycopg[binary]`, `apscheduler`, `pytest`, `httpx`).
- `backend/database.py` — PostgreSQL engine (`DATABASE_URL` env var, defaulting to `postgresql+psycopg://yoma@127.0.0.1:5432/yoma_analytics`), `SessionLocal`, `Base`, and `get_db()`.
- `backend/models.py` — SQLAlchemy models:
  - `Conversation`: `id`, `started_at`, `updated_at`, `resolved_at`, `channel_type` (`'ai_only'`, `'human_only'`, `'handed_over'`), `ai_participated`, `human_participated`, `handed_over`, `status` (`'active_ai'`, `'waiting_human'`, `'active_human'`, `'resolved'`), `topic`, `message_count`, `agent_name`.
  - `ConversationEvent`: audit log of lifecycle transitions (`'created_ai'`, `'created_human'`, `'handed_over'`, `'resolved'`).
- `backend/simulator.py` — Initial 30-day historical data seeder (`seed_initial_data`) and continuous `APScheduler` background simulator (`SimulationManager`, running every 5 seconds via `simulate_step`) that creates new conversations, hands over active AI conversations to human agents, resolves active conversations, and increments message counts.
- `backend/app.py` — FastAPI service exposing:
  - `GET /api/health`
  - `GET /api/analytics?from=YYYY-MM-DD&to=YYYY-MM-DD` — SQL-aggregated summary and daily series (`{ period, summary, daily }`).
  - `GET /api/conversations?from=YYYY-MM-DD&to=YYYY-MM-DD&limit=15` — Recent conversation records and lifecycle events.
  - `GET /api/simulation/status`
  - `POST /api/simulation/toggle` — Pause or resume the background simulator.
  - `POST /api/simulation/step` — Trigger one immediate simulation tick.
- `backend/test_analytics.py` — Pytest suite verifying logical consistency invariants, date-range filtering/zero-day gap filling, and simulator transitions.

### Frontend (`frontend/`)
- `frontend/package.json` — React 18, Vite 5, Chart.js 4, `react-chartjs-2`, `lucide-react`.
- `frontend/vite.config.js` — Dev server on port `5173` with `/api` proxied to `http://127.0.0.1:8000`.
- `frontend/src/App.jsx` — Main Yoma-styled dashboard with UTC date-range filter, **Load Analytics** button, 5-second auto-refresh, simulation controls (**Pause/Resume**, **Simulate Event**), 4x2 KPI card grid, **Conversation analysis** breakdown table, 3 daily trend bar charts, and **Recent conversation activity** table.
- `frontend/src/components/YomaBarChart.jsx` — Reusable Chart.js bar chart component styled with Yoma crimson (`#c8102e`).
- `frontend/src/App.css` — Yoma Admin Portal theme (`#fdf7f7` KPI cards, `#efe1e2` borders, `#c8102e` primary accents).

## Logical Consistency Rules (Must Be Preserved)

When modifying database queries, simulation logic, or analytics aggregations, always preserve these invariants:
1. A conversation that starts with AI and is handed over to a human agent is counted in **both** `ai_conversations` and `human_conversations`, **and** in `handed_over_conversations`, **but only once** in `unique_conversations`:
   - `unique_conversations == ai_only_conversations + human_only_conversations + handed_over_conversations`
   - `ai_conversations == ai_only_conversations + handed_over_conversations`
   - `human_conversations == human_only_conversations + handed_over_conversations`
2. `resolved_handoffs <= handed_over_conversations` (only conversations with `handed_over = True` and `status = 'resolved'` count as resolved handoffs).
3. `channel_type` must always stay synchronized with `ai_participated`, `human_participated`, and `handed_over`.

## Setup, Run & Test Instructions

### 1. Install Dependencies
```powershell
python -m pip install -r backend/requirements.txt
npm --prefix frontend install
```

### 2. Start PostgreSQL & Run Backend / Frontend (Development)
Start the local PostgreSQL 18 cluster (if not already running):
```powershell
& "C:\Program Files\PostgreSQL\18\bin\pg_ctl.exe" -D "backend\pgdata" -l "backend\pgdata\postgres.log" -o "-p 5432 -h 127.0.0.1" start
```
(Or use `docker compose up -d` with `DATABASE_URL=postgresql+psycopg://yoma:yoma_pass@127.0.0.1:5432/yoma_analytics`.)

Start the FastAPI backend (port `8000`):
```powershell
python -m uvicorn app:app --app-dir backend --host 127.0.0.1 --port 8000
```

In a separate terminal, start the Vite frontend (port `5173`):
```powershell
npm --prefix frontend run dev
```

Open `http://localhost:5173/` in a browser.

### 3. Verification Commands
Run backend unit tests:
```powershell
python -m pytest backend/test_analytics.py -v
```

Verify frontend production build:
```powershell
npm --prefix frontend run build
```
