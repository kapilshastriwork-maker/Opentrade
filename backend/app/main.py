from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from app.data.loader import DatasetError
from app.data.profiles import ProfileError, profiles_overview
from app.engine.simulator import run_backtest
from app.schemas import BacktestRequest, BacktestResult, PreflightResult, ProfilesResponse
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


@app.get("/api/profiles")
def profiles() -> ProfilesResponse:
    try:
        return profiles_overview()
    except ProfileError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/preflight")
def preflight(request: BacktestRequest) -> PreflightResult:
    return validate_request(request)


@app.post("/api/backtest")
def backtest(request: BacktestRequest) -> BacktestResult:
    preflight_result = validate_request(request)
    if not preflight_result.valid:
        raise HTTPException(status_code=422, detail=preflight_result.errors)
    try:
        return run_backtest(request)
    except (ProfileError, DatasetError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
