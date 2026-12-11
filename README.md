# Opentrade

**Deterministic multi-market backtesting with 4M-context SubQ Savant forensics.**

Opentrade simulates a trading strategy bar by bar with exact `decimal.Decimal` money math,
real broker/tax/market profiles, and an explicit audit trail - then hands the entire run
(candles + documents + audit log) to SubQ Savant 1.4 in a single request for cross-modal
causal analysis and A/B refinement.

## Why Opentrade beats existing AI backtesters (e.g. Tradl AI)

- **Zero silent rejection.** Every blocked entry becomes an explicit `RejectionRecord`
  with a `reason_code` (`INSUFFICIENT_MARGIN`, `LOT_SIZE_ROUNDED_TO_ZERO`,
  `T1_SETTLEMENT_LOCK`, `DAILY_LOSS_LIMIT`, ...). Tradl-style tools quietly return
  "0 trades"; Opentrade tells you exactly why each one was refused.
- **Deterministic money.** All P&L, fees, taxes, margins and balances use
  `decimal.Decimal`. The LLM never computes a number: every A/B figure is recomputed by
  the simulator.
- **Realistic market mechanics.** Brokerage models (`MIN_FLAT_OR_PCT`, `PER_SHARE`,
  `FLAT`), STT/stamp duty/exchange/SEBI/GST, SEC/FINRA fees, tax regimes (India 31.2%,
  US 24%, UAE 0%), lot sizes, T+1 settlement locks, leverage, and active/backup capital
  split with an untouched vault.
- **Ambiguity Guard.** On daily bars where SL and TP could both have hit, the trade is
  flagged `is_ambiguous_bar` with conservative worst/best PnL bounds instead of a guess.
- **One 4M-token request, not RAG spaghetti.** No vector database, no chunking, no lost
  context: candles, PDFs and the full audit log go to Savant together.

## Architecture

```
┌────────────────── frontend/ (Next.js 16 · TypeScript strict · Tailwind 4) ──────────────────┐
│ Quant Terminal: judge presets · strategy workbench · profit waterfall · equity chart        │
│ audit logs · Contextmax meter · forensics panel                                             │
└──────────────────────────────────────────────┬─────────────────────────────────────────────┘
                                               │ REST /api/*  (http://localhost:8000)
┌──────────────────────────────────────────────▼─────────────────────────────────────────────┐
│ backend/ (FastAPI · Python 3.12+)                                                          │
│  engine/   pure Decimal kernel: portfolio · fees · taxes · simulator                       │
│  data/     OHLCV loader (CSV, yfinance + disk cache) · versioned profile resolver           │
│  validator · savant/ (client · packer · workflows)                                          │
└──────────────────────────────────────────────┬─────────────────────────────────────────────┘
                                               │ ONE request · up to 4,194,304 tokens
┌──────────────────────────────────────────────▼─────────────────────────────────────────────┐
│ SubQ Savant 1.4 · model subq-savant-1.4 · https://api.subq.ai/v1                            │
└────────────────────────────────────────────────────────────────────────────────────────────┘
```

## How SubQ Savant 1.4 uses 4M tokens in one request

`subq-savant-1.4` has a **4,194,304-token** context window. Opentrade uses it in two modes:

1. **PDF-to-Config**
   - `POST /api/savant/compile` turns natural language into a `BacktestRequest`, then
     deterministically repairs inverted schedules and re-runs the validator.
   - `POST /api/savant/extract-profile` reads broker/tax circulars and returns strictly
     validated `BrokerProfile` / `TaxProfile` JSON.

2. **Zero-RAG Cross-Modal Forensics**
   - `POST /api/savant/forensics` packs the primary and extra OHLCV datasets, the broker,
     tax and catalyst PDFs, and the complete trades/rejections/waterfall audit log into a
     single prompt (default budget 3.8M of the 4.19M limit).
   - When over budget, secondary datasets and the oldest candles are compacted first and
     flagged (`compacted: true`) in the `TokenBreakdown`; audit logs and PDFs are never
     dropped.
   - Savant returns findings with document-linked evidence quotes plus a proposed
     `BacktestRequest`. The server deep-merges, repairs, validates, re-simulates and reports
     an exact A/B comparison.

API invariants enforced in code: `temperature` is omitted (or exactly `1`), and
`reasoning_effort` is always one of `low | high | max` - reasoning is never disabled.

## Judge presets (one click each)

| Preset | What it proves |
| --- | --- |
| **HDFCBANK Nov 2026 (₹20k \| 5x MIS)** | 20 real NSE sessions through Zerodha MIS + Indian tax: full profit waterfall. |
| **NIFTY 50 F&O (65-Lot Trap)** | ₹20k rounds to **0 lots** of 65 - you see explicit `LOT_SIZE_ROUNDED_TO_ZERO` rejections, not silent zero trades. |
| **US Multi-Broker (HDFCBANK/AAPL \| IBKR + IRS)** | Swaps to US Reg-T market, IBKR per-share fees and IRS tax; tries cached `yfinance` data and falls back to the bundled dataset offline. |

## Quickstart

```bash
cp .env.example .env          # add your SUBQ_API_KEY (needed only for Savant endpoints)
```

Backend:

```bash
cd backend
uv sync --extra dev
uv run uvicorn app.main:app --reload --port 8000
```

Frontend:

```bash
cd frontend
npm install
npm run dev                  # http://localhost:3000
```

The frontend talks to `NEXT_PUBLIC_API_URL` (default `http://localhost:8000`).

## Repository layout

```
backend/   FastAPI service · app/ (engine, data, savant, validator) · tests/
frontend/  Next.js App Router terminal · src/app · src/components · src/lib
data/      datasets/ · profiles/{markets,brokers,taxes}/ · pdfs/ · cache/ (gitignored)
```

## Demo flow for judges

1. Click **HDFCBANK Nov 2026** - watch the waterfall, equity curve and trade log.
2. Click **NIFTY 50 F&O (65-Lot Trap)** - switch to the Rejection Audit tab.
3. Tick the catalyst PDF, keep reasoning effort at **high**, press
   **Run 4M-Context Savant Forensics** - inspect findings and the A/B deltas.
4. Edit SL/TP in the workbench and re-run to see deterministic differences.

## Verification

```bash
cd backend && uv run ruff check app tests && uv run mypy app && uv run pytest -v
cd frontend && npm run lint && npx tsc --noEmit && npm run build
```

## Screenshots & demo

> Placeholder - add `docs/demo.gif` and terminal screenshots here before submission.

- `docs/terminal.png` - dark Quant Terminal with the HDFCBANK preset loaded
- `docs/rejections.png` - NIFTY 50 lot-size rejection audit
- `docs/forensics.png` - Savant findings + A/B comparison
