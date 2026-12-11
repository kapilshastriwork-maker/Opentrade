from __future__ import annotations

from collections.abc import Sequence
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.data import loader
from app.data.loader import load_bars
from app.engine.simulator import run_backtest
from app.main import app
from app.savant import client as savant_client
from app.savant import packer, workflows
from app.savant.client import SubQSavantClient
from app.savant.workflows import run_full_context_forensics
from app.schemas import BacktestRequest, ForensicsRequest, StrategySpec


class _FakeEncoding:
    def encode(self, text: str) -> list[int]:
        return list(range(len(text)))


@pytest.fixture(autouse=True)
def fake_encoding(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(packer, "_get_encoding", lambda: _FakeEncoding())


class _StubClient(SubQSavantClient):
    def __init__(self, payloads: list[dict[str, Any]]) -> None:
        self._payloads = payloads
        self._model = "subq-savant-1.4"

    def complete_json(
        self,
        messages: Sequence[dict[str, Any]],
        *,
        temperature: int | float | Decimal | None = None,
        reasoning_effort: str = "high",
        response_format: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if not self._payloads:
            raise AssertionError("stub client has no payloads left")
        return self._payloads.pop(0)


def _write_dataset(path: Path, start: date, weekdays: int, base: Decimal) -> None:
    lines = ["date,open,high,low,close,volume"]
    price = base
    day = start
    written = 0
    while written < weekdays:
        if day.weekday() < 5:
            open_price = price
            close = price + Decimal("2.50") if written % 3 else price - Decimal("3.00")
            high = max(open_price, close) + Decimal("5.00")
            low = min(open_price, close) - Decimal("4.00")
            lines.append(
                f"{day.isoformat()},{open_price:.2f},{high:.2f},{low:.2f},{close:.2f},1000"
            )
            price = close
            written += 1
        day += timedelta(days=1)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


@pytest.fixture
def synthetic_workspace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    datasets_dir = tmp_path / "datasets"
    datasets_dir.mkdir()
    _write_dataset(datasets_dir / "pack_primary.csv", date(2026, 6, 1), 130, Decimal("500"))
    _write_dataset(datasets_dir / "pack_extra.csv", date(2025, 1, 1), 60, Decimal("300"))
    monkeypatch.setattr(loader, "DATASETS_DIR", datasets_dir)
    return datasets_dir


def _synthetic_request() -> BacktestRequest:
    return BacktestRequest(
        dataset="pack_primary.csv",
        strategy=StrategySpec(total_capital=Decimal("20000"), leverage=Decimal("5.0")),
    )


def _section(prompt: str, marker: str) -> str:
    start = prompt.index(marker)
    end = prompt.find("\n=== ", start + 1)
    return prompt[start:] if end == -1 else prompt[start:end]


def test_pack_full_context_compacts_ohlcv_and_preserves_audit(
    synthetic_workspace: Path,
) -> None:
    request = _synthetic_request()
    result = run_backtest(request)
    pdf_paths = [
        "sample_broker_circular.pdf",
        "sample_india_tax_rules.pdf",
        "sample_macro_earnings_brief.pdf",
    ]
    packed, pdfs, breakdown = packer.pack_full_context(
        request,
        result,
        pdf_paths=pdf_paths,
        extra_ohlcv_datasets=["pack_extra.csv"],
        max_input_tokens=10_000_000,
    )
    assert len(pdfs) == 3
    assert breakdown.compacted is False
    assert breakdown.broker_pdf_tokens > 0
    assert breakdown.tax_pdf_tokens > 0
    assert breakdown.catalyst_pdf_tokens > 0
    assert breakdown.total_tokens == (
        breakdown.prompt_tokens
        + breakdown.ohlcv_tokens
        + breakdown.broker_pdf_tokens
        + breakdown.tax_pdf_tokens
        + breakdown.catalyst_pdf_tokens
        + breakdown.audit_log_tokens
    )
    assert '"waterfall"' in packed
    assert "=== OHLCV: pack_extra.csv" in packed

    primary_bars = load_bars("pack_primary.csv")
    first_date = primary_bars[0].date.isoformat()
    last_date = primary_bars[-1].date.isoformat()

    base_tokens = breakdown.total_tokens - breakdown.ohlcv_tokens
    cap = base_tokens + breakdown.ohlcv_tokens // 2
    packed_small, _, compacted = packer.pack_full_context(
        request,
        result,
        pdf_paths=pdf_paths,
        extra_ohlcv_datasets=["pack_extra.csv"],
        max_input_tokens=cap,
    )
    assert compacted.compacted is True
    assert compacted.total_tokens <= cap
    assert "=== COMPACTION ===" in packed_small
    audit_section = _section(packed_small, "=== AUDIT LOG")
    assert '"trades"' in audit_section
    assert '"waterfall"' in audit_section
    primary_section = _section(packed_small, "=== OHLCV: pack_primary.csv")
    assert last_date in primary_section
    assert first_date not in primary_section
    assert "=== OHLCV: pack_extra.csv" not in packed_small
    assert "dropped secondary OHLCV dataset pack_extra.csv" in packed_small


def _phase1_request() -> BacktestRequest:
    return BacktestRequest(
        dataset="hdfcbank_nov2026_daily.csv",
        strategy=StrategySpec(
            total_capital=Decimal("20000"),
            active_capital_pct=Decimal("0.5"),
            leverage=Decimal("5.0"),
            daily_max_loss_pct=Decimal("0.02"),
            sl_points=Decimal("10"),
            tp_points=Decimal("30"),
            slippage_pct=Decimal("0"),
        ),
    )


def _forensics_payload() -> dict[str, Any]:
    return {
        "summary": "Nov 23 reversal drove the drawdown; a tighter stop helps.",
        "findings": [
            {
                "trade_date": "2026-11-23",
                "outcome": "SL",
                "linked_document": "sample_macro_earnings_brief.pdf",
                "evidence_quote": "Sharp intraday reversal - open near 855, low near 814",
                "explanation": "Stop-loss triggered as the bank index faded.",
            }
        ],
        "proposed_request": {
            "strategy": {"sl_points": "8", "tp_points": "24"},
            "market": {
                "entry_after": "09:15:00",
                "no_new_entry_after": "09:15:00",
                "square_off": "15:15:00",
                "stop_monitoring": "15:15:00",
            },
        },
    }


def test_run_full_context_forensics_uses_simulator_for_ab() -> None:
    request = ForensicsRequest(
        backtest_request=_phase1_request(),
        pdf_paths=["sample_macro_earnings_brief.pdf"],
    )
    response = run_full_context_forensics(request, client=_StubClient([_forensics_payload()]))
    assert response.repair_notes
    assert response.findings[0].trade_date == date(2026, 11, 23)
    assert response.proposed_request.strategy.total_capital == Decimal("20000")
    assert response.proposed_request.strategy.sl_points == Decimal("8")
    assert response.proposed_request.strategy.tp_points == Decimal("24")
    expected = run_backtest(response.proposed_request)
    comparison = response.ab_comparison
    assert comparison.proposed_result.waterfall.profit_in_bank == (
        expected.waterfall.profit_in_bank
    )
    assert comparison.profit_in_bank_delta == (
        expected.waterfall.profit_in_bank - comparison.original_result.waterfall.profit_in_bank
    )
    assert comparison.original_result.waterfall.gross_pnl == Decimal("3082.00")
    assert comparison.rejection_count_delta == (
        len(expected.rejections) - len(comparison.original_result.rejections)
    )
    assert comparison.max_drawdown_delta == (
        expected.waterfall.max_drawdown_pct - comparison.original_result.waterfall.max_drawdown_pct
    )


def _forensics_api_payload() -> dict[str, Any]:
    return {
        "backtest_request": _phase1_request().model_dump(mode="json"),
        "pdf_paths": [],
    }


def test_forensics_preview_endpoint() -> None:
    response = TestClient(app).post(
        "/api/savant/forensics/preview-tokens", json=_forensics_api_payload()
    )
    assert response.status_code == 200
    body = response.json()
    assert body["total_tokens"] > 0
    assert body["context_limit"] == 4_194_304


def test_forensics_endpoint_with_stub(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(workflows, "_default_client", lambda: _StubClient([_forensics_payload()]))
    response = TestClient(app).post("/api/savant/forensics", json=_forensics_api_payload())
    assert response.status_code == 200
    body = response.json()
    assert body["summary"]
    assert body["findings"][0]["trade_date"] == "2026-11-23"
    assert body["repair_notes"]


def test_forensics_endpoint_returns_503_without_api_key(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("SUBQ_API_KEY", raising=False)
    monkeypatch.setattr(savant_client, "ENV_FILE", tmp_path / "missing.env")
    response = TestClient(app).post("/api/savant/forensics", json=_forensics_api_payload())
    assert response.status_code == 503
