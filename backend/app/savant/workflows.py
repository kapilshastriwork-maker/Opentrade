from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import time
from pathlib import Path
from typing import Any, Literal

from pydantic import ValidationError

from app.savant.client import SavantResponseError, SubQSavantClient, build_user_content
from app.savant.packer import TokenBreakdown, build_token_breakdown
from app.schemas import (
    BacktestRequest,
    BrokerProfile,
    PreflightResult,
    StrictModel,
    TaxProfile,
)
from app.validator import validate_request

PDFS_DIR = Path(__file__).resolve().parents[3] / "data" / "pdfs"

ProfileKind = Literal["broker", "tax"]

COMPILE_SYSTEM_PROMPT = (
    "You compile natural-language trading strategies into a strict JSON BacktestRequest "
    "for the Opentrade simulator. Reply with a single JSON object and no prose. "
    "Use HH:MM:SS strings for market times and prefer bundled datasets."
)

EXTRACT_SYSTEM_PROMPT = (
    "You extract broker or tax profiles from documents into strict JSON. "
    "Reply with a single JSON object and no prose."
)


class PdfPathError(ValueError):
    """Raised when a PDF path is invalid or escapes data/pdfs/."""


class CompileRequest(StrictModel):
    prompt: str
    pdf_paths: list[str] = []


class ExtractProfileRequest(StrictModel):
    pdf_path: str
    profile_kind: ProfileKind


class CompileResponse(StrictModel):
    request: BacktestRequest
    preflight: PreflightResult
    repair_notes: list[str]
    token_breakdown: TokenBreakdown


def resolve_pdf_path(raw_path: str | Path) -> Path:
    candidate = Path(raw_path)
    base = PDFS_DIR.resolve()
    resolved = (candidate if candidate.is_absolute() else PDFS_DIR / candidate).resolve()
    if not resolved.is_relative_to(base):
        raise PdfPathError(f"PDF path {str(raw_path)!r} escapes data/pdfs/")
    if resolved.suffix.lower() != ".pdf":
        raise PdfPathError(f"PDF path {str(raw_path)!r} must end with .pdf")
    if not resolved.is_file():
        raise PdfPathError(f"PDF not found: {resolved}")
    return resolved


def _default_client() -> SubQSavantClient:
    return SubQSavantClient()


def _to_seconds(value: time) -> int:
    return value.hour * 3600 + value.minute * 60 + value.second


def _from_seconds(total: int) -> time:
    clamped = max(0, min(total, 23 * 3600 + 59 * 60 + 59))
    return time(clamped // 3600, (clamped % 3600) // 60, clamped % 60)


def repair_market_schedule(request: BacktestRequest) -> tuple[BacktestRequest, list[str]]:
    market = request.market
    notes: list[str] = []
    entry = _to_seconds(market.entry_after)
    no_new = _to_seconds(market.no_new_entry_after)
    square = _to_seconds(market.square_off)
    stop = _to_seconds(market.stop_monitoring)
    if no_new <= entry:
        repaired = entry + 60
        notes.append(
            f"no_new_entry_after {market.no_new_entry_after} -> {_from_seconds(repaired)}: "
            f"must be after entry_after {market.entry_after}"
        )
        no_new = repaired
    if square <= no_new:
        repaired = no_new + 60
        notes.append(
            f"square_off {market.square_off} -> {_from_seconds(repaired)}: "
            "must be after no_new_entry_after"
        )
        square = repaired
    if stop <= square:
        repaired = square + 60
        notes.append(
            f"stop_monitoring {market.stop_monitoring} -> {_from_seconds(repaired)}: "
            "must be after square_off"
        )
        stop = repaired
    if not notes:
        return request, []
    repaired_market = market.model_copy(
        update={
            "no_new_entry_after": _from_seconds(no_new),
            "square_off": _from_seconds(square),
            "stop_monitoring": _from_seconds(stop),
        }
    )
    return request.model_copy(update={"market": repaired_market}), notes


def compile_strategy_from_prompt(
    nl_prompt: str,
    pdf_paths: Sequence[str | Path] | None = None,
    *,
    client: SubQSavantClient | None = None,
) -> CompileResponse:
    resolved_pdfs = [resolve_pdf_path(path) for path in (pdf_paths or [])]
    active_client = client if client is not None else _default_client()
    schema = json.dumps(BacktestRequest.model_json_schema(), indent=2)
    user_text = (
        f"Compile this strategy into BacktestRequest JSON:\n\n{nl_prompt}\n\n"
        f"The JSON must validate against this schema:\n{schema}"
    )
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": COMPILE_SYSTEM_PROMPT},
        {"role": "user", "content": build_user_content(user_text, resolved_pdfs)},
    ]
    payload = active_client.complete_json(messages)
    try:
        request = BacktestRequest.model_validate(payload)
    except ValidationError as exc:
        raise SavantResponseError(
            f"SubQ Savant returned an invalid BacktestRequest: {exc}"
        ) from exc
    repaired_request, repair_notes = repair_market_schedule(request)
    preflight = validate_request(repaired_request)
    token_breakdown = build_token_breakdown(
        user_text,
        resolved_pdfs,
        audit_text=json.dumps(repaired_request.model_dump(mode="json"), sort_keys=True),
    )
    return CompileResponse(
        request=repaired_request,
        preflight=preflight,
        repair_notes=repair_notes,
        token_breakdown=token_breakdown,
    )


def extract_profile_from_pdf(
    pdf_path: str | Path,
    profile_kind: ProfileKind,
    *,
    client: SubQSavantClient | None = None,
) -> BrokerProfile | TaxProfile:
    resolved = resolve_pdf_path(pdf_path)
    active_client = client if client is not None else _default_client()
    model: type[BrokerProfile] | type[TaxProfile] = (
        BrokerProfile if profile_kind == "broker" else TaxProfile
    )
    schema = json.dumps(model.model_json_schema(), indent=2)
    user_text = (
        f"Extract a {profile_kind} profile from the attached PDF. Values stated in the "
        f"document override defaults. The JSON must validate against this schema:\n{schema}"
    )
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": EXTRACT_SYSTEM_PROMPT},
        {"role": "user", "content": build_user_content(user_text, [resolved])},
    ]
    payload = active_client.complete_json(messages)
    try:
        return model.model_validate(payload)
    except ValidationError as exc:
        raise SavantResponseError(
            f"SubQ Savant returned an invalid {profile_kind} profile: {exc}"
        ) from exc
