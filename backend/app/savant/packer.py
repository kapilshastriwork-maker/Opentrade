from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path

import tiktoken
from pypdf import PdfReader

from app.data.loader import Bar, load_bars
from app.engine.simulator import load_request_bars
from app.schemas import BacktestRequest, BacktestResult, TokenBreakdown

DEFAULT_MAX_INPUT_TOKENS = 3_800_000
ENCODING_NAME = "cl100k_base"
PDFS_DIR = Path(__file__).resolve().parents[3] / "data" / "pdfs"

FORENSICS_PROMPT = (
    "You are Opentrade's forensic trading analyst. You receive raw OHLCV candles, "
    "broker/tax/catalyst PDFs and a complete audit log of a deterministic backtest. "
    "Cross-reference all three modalities, explain the causal chain behind each outcome, "
    "and propose ONE refined BacktestRequest. Reply with a single JSON object and no prose: "
    '{"summary": str, "findings": [{"trade_date": "YYYY-MM-DD", "outcome": str, '
    '"linked_document": str, "evidence_quote": str, "explanation": str}], '
    '"proposed_request": object}. proposed_request may contain only the fields you want to '
    "change; the server deep-merges it over the original request and recomputes P&L."
)


class PdfPathError(ValueError):
    """Raised when a PDF path is invalid or escapes data/pdfs/."""


class ContextBudgetError(ValueError):
    """Raised when the protected context (prompt, PDFs, audit log) exceeds the budget."""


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


def _get_encoding() -> tiktoken.Encoding:
    return tiktoken.get_encoding(ENCODING_NAME)


def count_tokens(text: str) -> int:
    if not text:
        return 0
    return len(_get_encoding().encode(text))


def extract_pdf_text(pdf_path: Path) -> str:
    reader = PdfReader(str(pdf_path))
    chunks: list[str] = []
    for page in reader.pages:
        chunks.append(page.extract_text() or "")
    return "\n".join(chunks).strip()


def compact_ohlcv_rows(bars: Sequence[Bar]) -> list[str]:
    return [
        f"{bar.date.isoformat()},{bar.open},{bar.high},{bar.low},{bar.close},{bar.volume}"
        for bar in bars
    ]


def ohlcv_text(bars: Sequence[Bar]) -> str:
    rows = compact_ohlcv_rows(bars)
    if not rows:
        return ""
    return "\n".join(["date,open,high,low,close,volume", *rows])


def _classify_pdf(path: Path) -> str:
    lowered = path.name.lower()
    if "broker" in lowered:
        return "broker"
    if "tax" in lowered:
        return "tax"
    return "catalyst"


def build_token_breakdown(
    prompt: str,
    pdf_paths: Sequence[Path] = (),
    ohlcv_bars: Sequence[Bar] = (),
    audit_text: str = "",
    *,
    broker_pdf_paths: Sequence[Path] = (),
    tax_pdf_paths: Sequence[Path] = (),
    catalyst_pdf_paths: Sequence[Path] = (),
) -> TokenBreakdown:
    broker_paths = list(broker_pdf_paths)
    tax_paths = list(tax_pdf_paths)
    catalyst_paths = list(catalyst_pdf_paths)
    for path in pdf_paths:
        kind = _classify_pdf(path)
        if kind == "broker":
            broker_paths.append(path)
        elif kind == "tax":
            tax_paths.append(path)
        else:
            catalyst_paths.append(path)
    prompt_tokens = count_tokens(prompt)
    broker_tokens = sum(count_tokens(extract_pdf_text(path)) for path in broker_paths)
    tax_tokens = sum(count_tokens(extract_pdf_text(path)) for path in tax_paths)
    catalyst_tokens = sum(count_tokens(extract_pdf_text(path)) for path in catalyst_paths)
    ohlcv_tokens = count_tokens(ohlcv_text(ohlcv_bars))
    audit_tokens = count_tokens(audit_text)
    return TokenBreakdown(
        prompt_tokens=prompt_tokens,
        ohlcv_tokens=ohlcv_tokens,
        broker_pdf_tokens=broker_tokens,
        tax_pdf_tokens=tax_tokens,
        catalyst_pdf_tokens=catalyst_tokens,
        audit_log_tokens=audit_tokens,
        total_tokens=(
            prompt_tokens
            + ohlcv_tokens
            + broker_tokens
            + tax_tokens
            + catalyst_tokens
            + audit_tokens
        ),
    )


def audit_log_text(result: BacktestResult) -> str:
    payload = {
        "trades": [trade.model_dump(mode="json") for trade in result.trades],
        "rejections": [rejection.model_dump(mode="json") for rejection in result.rejections],
        "waterfall": result.waterfall.model_dump(mode="json"),
    }
    return json.dumps(payload, separators=(",", ":"), sort_keys=True)


def _tail(rows: list[str], keep: int) -> list[str]:
    if keep <= 0:
        return []
    return rows[-keep:]


def _dataset_label(request: BacktestRequest) -> str:
    if request.yfinance_symbol is not None:
        return f"yfinance:{request.yfinance_symbol}"
    return request.dataset


def pack_full_context(
    backtest_request: BacktestRequest,
    backtest_result: BacktestResult,
    *,
    pdf_paths: Sequence[str | Path] = (),
    extra_ohlcv_datasets: Sequence[str] = (),
    max_input_tokens: int = DEFAULT_MAX_INPUT_TOKENS,
    prompt: str = FORENSICS_PROMPT,
) -> tuple[str, list[Path], TokenBreakdown]:
    if max_input_tokens <= 0:
        raise ValueError("max_input_tokens must be positive")
    resolved_pdfs = [resolve_pdf_path(path) for path in pdf_paths]
    role_paths: dict[str, list[Path]] = {"broker": [], "tax": [], "catalyst": []}
    for pdf in resolved_pdfs:
        role_paths[_classify_pdf(pdf)].append(pdf)
    broker_tokens = sum(count_tokens(extract_pdf_text(path)) for path in role_paths["broker"])
    tax_tokens = sum(count_tokens(extract_pdf_text(path)) for path in role_paths["tax"])
    catalyst_tokens = sum(count_tokens(extract_pdf_text(path)) for path in role_paths["catalyst"])
    pdf_tokens_total = broker_tokens + tax_tokens + catalyst_tokens
    audit_text = audit_log_text(backtest_result)
    audit_tokens = count_tokens(audit_text)
    base_tokens = count_tokens(prompt) + pdf_tokens_total + audit_tokens
    if base_tokens > max_input_tokens:
        raise ContextBudgetError(
            f"context does not fit: prompt + PDFs + audit log need {base_tokens} tokens but "
            f"max_input_tokens is {max_input_tokens}; protected content is never compacted"
        )

    primary_label = _dataset_label(backtest_request)
    primary_rows = compact_ohlcv_rows(load_request_bars(backtest_request))
    extra_sets: list[tuple[str, list[str]]] = [
        (name, compact_ohlcv_rows(load_bars(name))) for name in extra_ohlcv_datasets
    ]

    if resolved_pdfs:
        pdf_lines = "\n".join(
            f"- {kind}: {path.name}"
            for kind in ("broker", "tax", "catalyst")
            for path in role_paths[kind]
        )
    else:
        pdf_lines = "- none"

    def compaction_text(notes: Sequence[str]) -> str:
        if not notes:
            return ""
        return "=== COMPACTION ===\n" + "\n".join(f"- {note}" for note in notes)

    def ohlcv_headers(kept: Sequence[tuple[str, list[str]]]) -> str:
        return "\n".join(f"=== OHLCV: {name} ({len(rows)} rows kept) ===" for name, rows in kept)

    def header_text(notes: Sequence[str], kept: Sequence[tuple[str, list[str]]]) -> str:
        parts = [prompt]
        compaction = compaction_text(notes)
        if compaction:
            parts.append(compaction)
        parts.append(ohlcv_headers(kept))
        parts.append("=== AUDIT LOG: trades + rejections + waterfall ===")
        parts.append(f"=== ATTACHED PDFs ===\n{pdf_lines}")
        return "\n\n".join(parts) + "\n"

    def render(notes: Sequence[str], kept: Sequence[tuple[str, list[str]]]) -> str:
        parts = [prompt]
        compaction = compaction_text(notes)
        if compaction:
            parts.append(compaction)
        for name, rows in kept:
            parts.append(f"=== OHLCV: {name} ({len(rows)} rows kept) ===\n" + "\n".join(rows))
        parts.append("=== AUDIT LOG: trades + rejections + waterfall ===\n" + audit_text)
        parts.append(f"=== ATTACHED PDFs ===\n{pdf_lines}")
        return "\n\n".join(parts) + "\n"

    def ohlcv_data(kept: Sequence[tuple[str, list[str]]]) -> str:
        rows: list[str] = []
        for _, dataset_rows in kept:
            rows.extend(dataset_rows)
        return "\n".join(rows)

    def measure(
        notes: Sequence[str],
        kept: Sequence[tuple[str, list[str]]],
    ) -> tuple[int, int, int, str]:
        prompt_tokens = count_tokens(header_text(notes, kept))
        ohlcv_tokens = count_tokens(ohlcv_data(kept))
        total = prompt_tokens + ohlcv_tokens + pdf_tokens_total + audit_tokens
        return prompt_tokens, ohlcv_tokens, total, render(notes, kept)

    notes: list[str] = []
    all_kept: list[tuple[str, list[str]]] = [(primary_label, primary_rows), *extra_sets]
    prompt_tokens, ohlcv_tokens, total, packed = measure(notes, all_kept)
    compacted = False
    if total > max_input_tokens:
        compacted = True
        for name, _rows in reversed(extra_sets):
            notes.append(f"dropped secondary OHLCV dataset {name} to fit the context budget")
        low, high = 0, len(primary_rows)
        while low < high:
            mid = (low + high + 1) // 2
            _, _, candidate_total, _ = measure(notes, [(primary_label, _tail(primary_rows, mid))])
            if candidate_total <= max_input_tokens:
                low = mid
            else:
                high = mid - 1
        keep = low
        if keep < len(primary_rows):
            notes.append(
                f"trimmed {len(primary_rows) - keep} oldest primary OHLCV rows ({primary_label})"
            )
        prompt_tokens, ohlcv_tokens, total, packed = measure(
            notes, [(primary_label, _tail(primary_rows, keep))]
        )
        while keep > 0 and total > max_input_tokens:
            keep -= 1
            prompt_tokens, ohlcv_tokens, total, packed = measure(
                notes, [(primary_label, _tail(primary_rows, keep))]
            )
        if total > max_input_tokens:
            raise ContextBudgetError(
                f"context does not fit: even after dropping all OHLCV rows the payload needs "
                f"{total} tokens but max_input_tokens is {max_input_tokens}"
            )
    return (
        packed,
        resolved_pdfs,
        TokenBreakdown(
            prompt_tokens=prompt_tokens,
            ohlcv_tokens=ohlcv_tokens,
            broker_pdf_tokens=broker_tokens,
            tax_pdf_tokens=tax_tokens,
            catalyst_pdf_tokens=catalyst_tokens,
            audit_log_tokens=audit_tokens,
            total_tokens=total,
            compacted=compacted,
        ),
    )
