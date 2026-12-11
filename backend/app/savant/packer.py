from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import tiktoken
from pypdf import PdfReader

from app.data.loader import Bar
from app.schemas import StrictModel

CONTEXT_LIMIT = 4_194_304
ENCODING_NAME = "cl100k_base"


class TokenBreakdown(StrictModel):
    prompt_tokens: int
    pdf_tokens: int
    ohlcv_tokens: int
    audit_tokens: int
    total_tokens: int
    context_limit: int = CONTEXT_LIMIT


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


def ohlcv_text(bars: Sequence[Bar]) -> str:
    if not bars:
        return ""
    lines = ["date,open,high,low,close,volume"]
    lines.extend(
        f"{bar.date.isoformat()},{bar.open},{bar.high},{bar.low},{bar.close},{bar.volume}"
        for bar in bars
    )
    return "\n".join(lines)


def build_token_breakdown(
    prompt: str,
    pdf_paths: Sequence[Path] = (),
    ohlcv_bars: Sequence[Bar] = (),
    audit_text: str = "",
) -> TokenBreakdown:
    prompt_tokens = count_tokens(prompt)
    pdf_tokens = sum(count_tokens(extract_pdf_text(path)) for path in pdf_paths)
    ohlcv_tokens = count_tokens(ohlcv_text(ohlcv_bars))
    audit_tokens = count_tokens(audit_text)
    return TokenBreakdown(
        prompt_tokens=prompt_tokens,
        pdf_tokens=pdf_tokens,
        ohlcv_tokens=ohlcv_tokens,
        audit_tokens=audit_tokens,
        total_tokens=prompt_tokens + pdf_tokens + ohlcv_tokens + audit_tokens,
    )
