from __future__ import annotations

from datetime import time
from decimal import Decimal

from fastapi.testclient import TestClient

from app.engine.simulator import run_backtest
from app.main import app
from app.schemas import BacktestRequest, MarketProfile, StrategySpec
from app.validator import validate_request

DATASET = "hdfcbank_nov2026_daily.csv"


def _request(leverage: str = "5.0") -> BacktestRequest:
    return BacktestRequest(
        dataset=DATASET,
        strategy=StrategySpec(
            total_capital=Decimal("20000"),
            active_capital_pct=Decimal("0.5"),
            leverage=Decimal(leverage),
            daily_max_loss_pct=Decimal("0.02"),
            sl_points=Decimal("10"),
            tp_points=Decimal("30"),
            slippage_pct=Decimal("0"),
        ),
    )


def test_hdfcbank_nov2026_slice() -> None:
    result = run_backtest(_request())
    assert len(result.trades) == 20
    assert result.rejections == []
    assert result.ambiguous_bars == 0
    assert sum((trade.gross_pnl for trade in result.trades), Decimal("0")) == Decimal("3082.00")
    assert result.waterfall.gross_pnl == Decimal("3082.00")
    assert result.waterfall.backup_vault_untouched is True
    assert result.waterfall.profit_in_bank > 0


def test_cash_mode_emits_margin_rejections() -> None:
    result = run_backtest(_request(leverage="1.0"))
    assert result.trades == []
    assert len(result.rejections) == 20
    assert all(rejection.reason_code == "INSUFFICIENT_MARGIN" for rejection in result.rejections)
    assert all(
        rejection.required_margin > rejection.available_buying_power
        for rejection in result.rejections
    )


def test_validator_catches_inverted_entry_schedule() -> None:
    request = _request()
    request.market = MarketProfile(entry_after=time(10, 0), no_new_entry_after=time(10, 0))
    result = validate_request(request)
    assert result.valid is False
    assert any("no_new_entry_after" in error for error in result.errors)


def test_backtest_endpoint_returns_200() -> None:
    client = TestClient(app)
    response = client.post("/api/backtest", json=_request().model_dump(mode="json"))
    assert response.status_code == 200
    body = response.json()
    assert len(body["trades"]) == 20
    assert body["ambiguous_bars"] == 0
