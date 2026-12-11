# Opentrade

Market-simulation and trading-analysis platform.

## Stack

- **Backend**: Python 3.12+ / FastAPI, managed with `uv` (`fastapi`, `pydantic`, `polars`, `pandas`, `yfinance`, `openai`, `pypdf`, `tiktoken`, `httpx`).
- **Frontend**: Next.js App Router, TypeScript (strict), Tailwind CSS, `lightweight-charts`, `lucide-react`.
- **Data**: local CSVs and profiles under `data/`.

## Structure

```
backend/   FastAPI service (app/, tests/, pyproject.toml)
frontend/  Next.js dashboard (src/app/)
data/      datasets/, profiles/{markets,brokers,taxes}/, pdfs/
```

## Setup

Copy `.env.example` to `.env` and fill in `SUBQ_API_KEY`.

### Backend

```bash
cd backend
uv sync --extra dev
uv run uvicorn app.main:app --reload --port 8000
```

Health check: `GET http://localhost:8000/health`

### Frontend

```bash
cd frontend
npm install
npm run dev
```

The frontend expects the backend at `NEXT_PUBLIC_API_URL` (default `http://localhost:8000`).

## Verification

```bash
cd backend && uv run ruff check app tests && uv run mypy app && uv run pytest -v
cd frontend && npm run lint && npx tsc --noEmit
```
