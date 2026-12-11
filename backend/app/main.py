from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from app.data.loader import DatasetError
from app.data.profiles import ProfileError, profiles_overview
from app.engine.simulator import run_backtest
from app.savant.client import SavantAPIError, SavantConfigError, SavantResponseError
from app.savant.packer import ContextBudgetError
from app.savant.workflows import (
    CompileRequest,
    CompileResponse,
    ExtractProfileRequest,
    PdfPathError,
    compile_strategy_from_prompt,
    extract_profile_from_pdf,
    preview_forensics_tokens,
    run_full_context_forensics,
)
from app.schemas import (
    BacktestRequest,
    BacktestResult,
    BrokerProfile,
    ForensicsRequest,
    ForensicsResponse,
    PreflightResult,
    ProfilesResponse,
    TaxProfile,
    TokenBreakdown,
)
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


@app.post("/api/savant/compile")
def savant_compile(request: CompileRequest) -> CompileResponse:
    try:
        return compile_strategy_from_prompt(request.prompt, request.pdf_paths)
    except PdfPathError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except SavantConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except (SavantAPIError, SavantResponseError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/api/savant/extract-profile")
def savant_extract_profile(request: ExtractProfileRequest) -> BrokerProfile | TaxProfile:
    try:
        return extract_profile_from_pdf(request.pdf_path, request.profile_kind)
    except PdfPathError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except SavantConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except (SavantAPIError, SavantResponseError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/api/savant/forensics/preview-tokens")
def savant_forensics_preview(request: ForensicsRequest) -> TokenBreakdown:
    try:
        return preview_forensics_tokens(request)
    except PdfPathError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except (DatasetError, ProfileError, ContextBudgetError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/savant/forensics")
def savant_forensics(request: ForensicsRequest) -> ForensicsResponse:
    try:
        return run_full_context_forensics(request)
    except PdfPathError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except SavantConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except (SavantAPIError, SavantResponseError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except (DatasetError, ProfileError, ContextBudgetError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
