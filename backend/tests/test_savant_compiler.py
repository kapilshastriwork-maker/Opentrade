from __future__ import annotations

from collections.abc import Sequence
from datetime import time
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.savant import client as savant_client
from app.savant import packer
from app.savant.client import (
    SavantResponseError,
    SubQSavantClient,
    build_completion_payload,
    parse_json_response,
)
from app.savant.workflows import (
    compile_strategy_from_prompt,
    extract_profile_from_pdf,
    resolve_pdf_path,
)
from app.schemas import BrokerProfile, TaxProfile


class _FakeEncoding:
    def encode(self, text: str) -> list[int]:
        return list(range(len(text.split()) + 1))


@pytest.fixture(autouse=True)
def fake_encoding(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(packer, "_get_encoding", lambda: _FakeEncoding())


class _StubClient(SubQSavantClient):
    def __init__(self, payloads: list[dict[str, Any]]) -> None:
        self._payloads = payloads
        self._model = "subq-savant-1.4"
        self.seen_messages: list[Sequence[dict[str, Any]]] = []

    def complete_json(
        self,
        messages: Sequence[dict[str, Any]],
        *,
        temperature: int | float | Decimal | None = None,
        reasoning_effort: str = "high",
        response_format: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        self.seen_messages.append(messages)
        if not self._payloads:
            raise AssertionError("stub client has no payloads left")
        return self._payloads.pop(0)


def test_build_completion_payload_enforces_subq_invariants() -> None:
    messages = [{"role": "user", "content": "hi"}]
    payload = build_completion_payload("subq-savant-1.4", messages)
    assert payload["model"] == "subq-savant-1.4"
    assert "temperature" not in payload
    assert payload["reasoning_effort"] == "high"

    allowed = build_completion_payload(
        "subq-savant-1.4",
        messages,
        temperature=1,
        reasoning_effort="max",
        response_format={"type": "json_object"},
    )
    assert allowed["temperature"] == 1
    assert allowed["reasoning_effort"] == "max"
    assert allowed["response_format"] == {"type": "json_object"}

    with pytest.raises(ValueError):
        build_completion_payload("subq-savant-1.4", messages, temperature=Decimal("0.2"))
    with pytest.raises(ValueError):
        build_completion_payload("subq-savant-1.4", messages, reasoning_effort="none")


def test_parse_json_response_handles_fences_and_errors() -> None:
    assert parse_json_response('```json\n{"a": 1}\n```') == {"a": 1}
    with pytest.raises(SavantResponseError):
        parse_json_response("not json at all")


def test_compile_strategy_repairs_inverted_schedule() -> None:
    payload = {
        "dataset": "hdfcbank_nov2026_daily.csv",
        "strategy": {"total_capital": "20000", "leverage": "5.0"},
        "market": {
            "entry_after": "09:15:00",
            "no_new_entry_after": "09:15:00",
            "square_off": "15:15:00",
            "stop_monitoring": "15:15:00",
        },
    }
    response = compile_strategy_from_prompt(
        "trade HDFC Bank intraday at open", client=_StubClient([payload])
    )
    assert response.repair_notes
    assert response.request.market.no_new_entry_after > response.request.market.entry_after
    assert response.request.market.stop_monitoring > response.request.market.square_off
    assert response.preflight.valid is True
    assert response.token_breakdown.total_tokens == (
        response.token_breakdown.prompt_tokens
        + response.token_breakdown.pdf_tokens
        + response.token_breakdown.ohlcv_tokens
        + response.token_breakdown.audit_tokens
    )


def test_extract_profile_from_sample_pdfs() -> None:
    broker_text = packer.extract_pdf_text(resolve_pdf_path("sample_broker_circular.pdf"))
    assert "0.03%" in broker_text
    broker_payload = {
        "id": "zerodha_india",
        "name": "Zerodha intraday",
        "brokerage_flat": "20",
        "brokerage_pct": "0.0003",
        "stt_sell_pct": "0.00025",
        "stamp_duty_buy_pct": "0.00003",
        "exchange_txn_pct": "0.0000297",
        "sebi_pct": "0.000001",
        "gst_pct": "0.18",
    }
    broker = extract_profile_from_pdf(
        "sample_broker_circular.pdf", "broker", client=_StubClient([broker_payload])
    )
    assert isinstance(broker, BrokerProfile)
    assert broker.brokerage_flat == Decimal("20")

    tax_text = packer.extract_pdf_text(resolve_pdf_path("sample_india_tax_rules.pdf"))
    assert "31.2%" in tax_text
    tax = extract_profile_from_pdf(
        "sample_india_tax_rules.pdf",
        "tax",
        client=_StubClient([{"id": "india_fy26", "name": "India FY26", "rate": "0.312"}]),
    )
    assert isinstance(tax, TaxProfile)
    assert tax.rate == Decimal("0.312")


def test_extract_profile_rejects_extra_fields() -> None:
    with pytest.raises(SavantResponseError):
        extract_profile_from_pdf(
            "sample_india_tax_rules.pdf",
            "tax",
            client=_StubClient([{"rate": "0.312", "unexpected_field": True}]),
        )


def test_compile_endpoint_returns_503_without_api_key(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("SUBQ_API_KEY", raising=False)
    monkeypatch.setattr(savant_client, "ENV_FILE", tmp_path / "missing.env")
    response = TestClient(app).post("/api/savant/compile", json={"prompt": "buy HDFC Bank at open"})
    assert response.status_code == 503


def test_compile_endpoint_rejects_pdf_traversal(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SUBQ_API_KEY", "test-key")
    response = TestClient(app).post(
        "/api/savant/compile",
        json={"prompt": "x", "pdf_paths": ["../../etc/passwd.pdf"]},
    )
    assert response.status_code == 400


def test_token_breakdown_tracks_components() -> None:
    pdf = resolve_pdf_path("sample_broker_circular.pdf")
    breakdown = packer.build_token_breakdown("hello world", [pdf], audit_text="audit trail")
    assert breakdown.pdf_tokens > 0
    assert breakdown.prompt_tokens > 0
    assert breakdown.audit_tokens > 0
    assert breakdown.ohlcv_tokens == 0
    assert breakdown.context_limit == 4_194_304
    assert breakdown.total_tokens == (
        breakdown.prompt_tokens
        + breakdown.pdf_tokens
        + breakdown.ohlcv_tokens
        + breakdown.audit_tokens
    )


def test_market_times_are_whole_minutes_in_repair() -> None:
    from app.savant.workflows import repair_market_schedule
    from app.schemas import BacktestRequest, MarketProfile, StrategySpec

    request = BacktestRequest(
        strategy=StrategySpec(total_capital=Decimal("20000")),
        market=MarketProfile(
            entry_after=time(9, 15),
            no_new_entry_after=time(9, 15),
            square_off=time(15, 15),
            stop_monitoring=time(15, 15),
        ),
    )
    repaired, notes = repair_market_schedule(request)
    assert len(notes) == 2
    assert repaired.market.no_new_entry_after == time(9, 16)
    assert repaired.market.stop_monitoring == time(15, 16)
