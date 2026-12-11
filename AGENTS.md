# AGENTS.md

Guidance for coding agents working in the Opentrade repository.

## Project overview

Opentrade is a market-simulation and trading-analysis platform.

- `backend/` - Python 3.12+ FastAPI service (market data, simulation, analysis).
- `frontend/` - Next.js App Router dashboard (TypeScript, Tailwind CSS, `lightweight-charts`).
- `data/` - local datasets, profiles, and PDFs consumed by the backend.

Keep the stack minimal: no database, Redis, Docker, or authentication unless explicitly requested.

## Repository layout

```
backend/
  app/                 FastAPI application package
  tests/               pytest suite
  pyproject.toml       project metadata, deps, ruff/mypy/pytest config
frontend/
  src/app/             Next.js App Router pages, layouts, styles
  package.json
  tsconfig.json        TypeScript (strict: true)
data/
  datasets/            OHLCV CSVs (date,open,high,low,close,volume)
  profiles/markets/    market profiles
  profiles/brokers/    broker profiles (fees, margins)
  profiles/taxes/      tax profiles (STT, capital gains)
  pdfs/                source PDFs for ingestion
```

## Commands

Run everything from the directory noted. Backend tooling lives inside the uv-managed
virtualenv, so always invoke it through `uv run`.

### Backend (`backend/`)

```bash
uv sync --extra dev                                   # install runtime + dev deps
uv run ruff check app tests                          # lint
uv run ruff format app tests                         # format
uv run mypy app                                      # typecheck
uv run pytest -v                                     # tests
uv run uvicorn app.main:app --reload --port 8000      # dev server
```

### Frontend (`frontend/`)

```bash
npm install          # install deps
npm run lint         # eslint
npx tsc --noEmit     # typecheck
npm run build        # production build
npm run dev          # dev server (http://localhost:3000)
```

## Engineering rules

### Money math: `decimal.Decimal` only

All monetary values (prices, PnL, fees, taxes, balances, margins) MUST use
`decimal.Decimal`. Never use `float` for money math. Parse inputs into `Decimal`
explicitly, quantize deliberately, and convert to `float` only at the display or
JSON-serialization boundary.

### Zero silent rejection

Nothing may be dropped, clamped, or ignored without an explicit signal:

- Invalid inputs raise validation errors (Pydantic/FastAPI 422 or an explicit exception).
- Any trade entry blocked at runtime during a simulation MUST emit an explicit
  `RejectionRecord` carrying a `reason_code` (plus enough context to debug it).

### SubQ Savant API constraints

- `base_url = https://api.subq.ai/v1`
- `model = subq-savant-1.4`
- NEVER send `temperature != 1` (omit it or send `1`).
- NEVER disable reasoning (no `reasoning_effort: "none"`, no thinking toggles).

### Code style

- Python: ruff (line length 100, target py312), mypy strict on `app`.
- TypeScript: `strict: true`, no `any` unless justified.
