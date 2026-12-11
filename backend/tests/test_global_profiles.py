from __future__ import annotations

from datetime import date
from decimal import Decimal

import pandas as pd
from fastapi.testclient import TestClient

from app.data import loader
from app.engine.simulator import run_backtest
from app.main import app
from app.schemas import BacktestRequest, StrategySpec

DATASET = "hdfcbank_nov2026_daily.csv"


def _strategy(total_capital: str = "20000", leverage: str | None = None) -> StrategySpec:
    return StrategySpec(
        total_capital=Decimal(total_capital),
        active_capital_pct=Decimal("0.5"),
        leverage=Decimal(leverage) if leverage is not None else None,
        daily_max_loss_pct=Decimal("0.02"),
        sl_points=Decimal("10"),
        tp_points=Decimal("30"),
        slippage_pct=Decimal("0"),
    )


def test_nifty_fo_lot_size_rounds_to_zero() -> None:
    request = BacktestRequest(dataset=DATASET, market_id="nse_fo", strategy=_strategy())
    result = run_backtest(request)
    assert result.trades == []
    assert len(result.rejections) == 20
    assert all(
        rejection.reason_code == "LOT_SIZE_ROUNDED_TO_ZERO" for rejection in result.rejections
    )


def test_broker_swaps_change_waterfall() -> None:
    def fee_signature(broker_id: str, market_id: str) -> tuple[Decimal, Decimal]:
        request = BacktestRequest(
            dataset=DATASET,
            market_id=market_id,
            broker_id=broker_id,
            tax_id="uae_zero",
            strategy=_strategy(leverage="5.0"),
        )
        waterfall = run_backtest(request).waterfall
        return (waterfall.brokerage, waterfall.statutory_charges)

    zerodha = fee_signature("zerodha_india", "nse_equity")
    groww = fee_signature("groww_india", "nse_equity")
    ibkr = fee_signature("ibkr_us", "us_equity")
    assert len({zerodha, groww, ibkr}) == 3


def test_china_sse_enforces_lot_and_t1_rules() -> None:
    lot_request = BacktestRequest(dataset=DATASET, market_id="china_sse", strategy=_strategy())
    lot_result = run_backtest(lot_request)
    assert lot_result.trades == []
    assert len(lot_result.rejections) == 20
    assert {rejection.reason_code for rejection in lot_result.rejections} == {
        "LOT_SIZE_ROUNDED_TO_ZERO"
    }

    t1_request = BacktestRequest(
        dataset=DATASET, market_id="china_sse", strategy=_strategy("200000")
    )
    t1_result = run_backtest(t1_request)
    assert t1_result.trades == []
    assert len(t1_result.rejections) == 20
    assert all(rejection.reason_code == "T1_SETTLEMENT_LOCK" for rejection in t1_result.rejections)


def _fake_frame() -> pd.DataFrame:
    frame = pd.DataFrame(
        {
            "Open": [100.0, 101.5],
            "High": [102.0, 103.0],
            "Low": [99.5, 100.5],
            "Close": [101.0, 102.5],
            "Volume": [1000.0, 2000.0],
        },
        index=pd.to_datetime(["2026-11-02", "2026-11-03"]),
    )
    frame.columns = pd.MultiIndex.from_tuples([(column, "TEST") for column in frame.columns])
    return frame


def test_load_yfinance_ohlcv_normalizes_and_caches(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(loader, "CACHE_DIR", tmp_path)
    calls: list[str] = []

    def fake_download(symbol: str, **_kwargs: object) -> pd.DataFrame:
        calls.append(symbol)
        return _fake_frame()

    monkeypatch.setattr(loader.yf, "download", fake_download)
    bars = loader.load_yfinance_ohlcv("TEST", date(2026, 11, 2), date(2026, 11, 3), "1d")
    assert [bar.date for bar in bars] == [date(2026, 11, 2), date(2026, 11, 3)]
    assert bars[0].open == Decimal("100.00")
    assert bars[1].close == Decimal("102.50")
    assert bars[1].volume == 2000
    assert len(calls) == 1
    cached = loader.load_yfinance_ohlcv("TEST", date(2026, 11, 2), date(2026, 11, 3), "1d")
    assert len(cached) == 2
    assert len(calls) == 1


def test_load_yfinance_falls_back_to_bundled_dataset(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(loader, "CACHE_DIR", tmp_path)

    def failing_download(symbol: str, **_kwargs: object) -> pd.DataFrame:
        raise RuntimeError("network unavailable")

    monkeypatch.setattr(loader.yf, "download", failing_download)
    bars = loader.load_yfinance_ohlcv("hdfcbank", date(2026, 11, 1), date(2026, 11, 30), "1d")
    assert len(bars) == 20


def test_profiles_endpoint_lists_profiles() -> None:
    client = TestClient(app)
    response = client.get("/api/profiles")
    assert response.status_code == 200
    body = response.json()
    assert {"nse_equity", "nse_fo", "us_equity", "china_sse"} <= {
        market["id"] for market in body["markets"]
    }
    assert {"zerodha_india", "groww_india", "upstox_india", "ibkr_us"} <= {
        broker["id"] for broker in body["brokers"]
    }
    assert {"india_fy26", "usa_irs", "uae_zero"} <= {tax["id"] for tax in body["taxes"]}
    assert DATASET in body["datasets"]
    assert "sample_broker_circular.pdf" in body["pdfs"]
