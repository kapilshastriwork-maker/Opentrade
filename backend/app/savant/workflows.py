from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import time
from pathlib import Path
from typing import Any, Literal

from pydantic import ValidationError

from app.engine.simulator import run_backtest
from app.savant.client import SavantResponseError, SubQSavantClient, build_user_content
from app.savant.packer import PDFS_DIR as PDFS_DIR
from app.savant.packer import PdfPathError as PdfPathError
from app.savant.packer import (
    build_token_breakdown,
    pack_full_context,
    resolve_pdf_path,
)
from app.schemas import (
    ABComparison,
    BacktestRequest,
    BrokerProfile,
    CausalFinding,
    ForensicsRequest,
    ForensicsResponse,
    PreflightResult,
    StrictModel,
    TaxProfile,
    TokenBreakdown,
)
from app.validator import validate_request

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

FORENSICS_SYSTEM_PROMPT = (
    "You are Opentrade's forensic analyst. Use the supplied candles, documents and audit "
    "log. Never invent P&L: the server recomputes every number deterministically."
)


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


class _ForensicsPayload(StrictModel):
    summary: str
    findings: list[CausalFinding]
    proposed_request: dict[str, Any]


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


def _deep_merge(base: Any, override: Any) -> Any:
    if isinstance(base, dict) and isinstance(override, dict):
        merged: dict[str, Any] = dict(base)
        for key, value in override.items():
            if key in merged:
                merged[key] = _deep_merge(merged[key], value)
            else:
                merged[key] = value
        return merged
    return override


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


def preview_forensics_tokens(request: ForensicsRequest) -> TokenBreakdown:
    result = run_backtest(request.backtest_request)
    _, _, breakdown = pack_full_context(
        request.backtest_request,
        result,
        pdf_paths=request.pdf_paths,
        extra_ohlcv_datasets=request.extra_ohlcv_datasets,
        max_input_tokens=request.max_input_tokens,
    )
    return breakdown


def run_full_context_forensics(
    request: ForensicsRequest,
    *,
    client: SubQSavantClient | None = None,
) -> ForensicsResponse:
    original_result = run_backtest(request.backtest_request)
    packed_prompt, pdfs_to_attach, breakdown = pack_full_context(
        request.backtest_request,
        original_result,
        pdf_paths=request.pdf_paths,
        extra_ohlcv_datasets=request.extra_ohlcv_datasets,
        max_input_tokens=request.max_input_tokens,
    )
    active_client = client if client is not None else _default_client()
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": FORENSICS_SYSTEM_PROMPT},
        {"role": "user", "content": build_user_content(packed_prompt, pdfs_to_attach)},
    ]
    payload = active_client.complete_json(messages, reasoning_effort=request.reasoning_effort)
    try:
        parsed = _ForensicsPayload.model_validate(payload)
    except ValidationError as exc:
        raise SavantResponseError(
            f"SubQ Savant returned an invalid forensics payload: {exc}"
        ) from exc
    merged: dict[str, Any] = _deep_merge(
        request.backtest_request.model_dump(mode="json"),
        parsed.proposed_request,
    )
    try:
        proposed = BacktestRequest.model_validate(merged)
    except ValidationError as exc:
        raise SavantResponseError(
            f"SubQ Savant proposed an invalid BacktestRequest: {exc}"
        ) from exc
    repaired, repair_notes = repair_market_schedule(proposed)
    preflight = validate_request(repaired)
    if not preflight.valid:
        raise SavantResponseError(
            f"SubQ Savant proposed a request that is still invalid after repair: {preflight.errors}"
        )
    proposed_result = run_backtest(repaired)
    comparison = ABComparison(
        original_result=original_result,
        proposed_result=proposed_result,
        profit_in_bank_delta=(
            proposed_result.waterfall.profit_in_bank - original_result.waterfall.profit_in_bank
        ),
        rejection_count_delta=len(proposed_result.rejections) - len(original_result.rejections),
        max_drawdown_delta=(
            proposed_result.waterfall.max_drawdown_pct - original_result.waterfall.max_drawdown_pct
        ),
    )
    return ForensicsResponse(
        token_breakdown=breakdown,
        summary=parsed.summary,
        findings=parsed.findings,
        proposed_request=repaired,
        repair_notes=repair_notes,
        ab_comparison=comparison,
    )
