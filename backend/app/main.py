from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from app.engine.simulator import run_backtest
from app.schemas import BacktestRequest, BacktestResult, PreflightResult
from app.validator import validate_request

app = FastAPI(title="Opentrade API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/preflight")
def preflight(request: BacktestRequest) -> PreflightResult:
    return validate_request(request)


@app.post("/api/backtest")
def backtest(request: BacktestRequest) -> BacktestResult:
    preflight_result = validate_request(request)
    if not preflight_result.valid:
        raise HTTPException(status_code=422, detail=preflight_result.errors)
    return run_backtest(request)
