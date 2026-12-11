from __future__ import annotations

from datetime import date, datetime, time
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict

ExitReason = Literal["SL", "TP", "EOD"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class MarketProfile(StrictModel):
    name: str = "NSE"
    timezone: str = "Asia/Kolkata"
    entry_after: time = time(9, 15)
    no_new_entry_after: time = time(15, 15)
    square_off: time = time(15, 20)
    stop_monitoring: time = time(15, 30)


class BrokerProfile(StrictModel):
    name: str = "default"
    brokerage_flat: Decimal = Decimal("20")
    brokerage_pct: Decimal = Decimal("0.0003")
    stt_sell_pct: Decimal = Decimal("0.00025")
    stamp_duty_buy_pct: Decimal = Decimal("0.00003")
    exchange_txn_pct: Decimal = Decimal("0.0000297")
    sebi_pct: Decimal = Decimal("0.000001")
    gst_pct: Decimal = Decimal("0.18")


class TaxProfile(StrictModel):
    name: str = "india-speculative"
    speculative_rate: Decimal = Decimal("0.312")


class StrategySpec(StrictModel):
    total_capital: Decimal
    active_capital_pct: Decimal = Decimal("0.5")
    leverage: Decimal = Decimal("5.0")
    daily_max_loss_pct: Decimal = Decimal("0.02")
    sl_points: Decimal = Decimal("10")
    tp_points: Decimal = Decimal("30")
    slippage_pct: Decimal = Decimal("0")


class BacktestRequest(StrictModel):
    dataset: str = "hdfcbank_nov2026_daily.csv"
    start_date: date | None = None
    end_date: date | None = None
    strategy: StrategySpec
    market: MarketProfile = MarketProfile()
    broker: BrokerProfile = BrokerProfile()
    tax: TaxProfile = TaxProfile()


class TradeRecord(StrictModel):
    date: date
    entry_price: Decimal
    exit_price: Decimal
    exit_reason: ExitReason
    qty: int
    gross_pnl: Decimal
    charges: Decimal
    net_pnl: Decimal
    is_ambiguous_bar: bool = False
    ambiguous_worst_pnl: Decimal = Decimal("0")
    ambiguous_best_pnl: Decimal = Decimal("0")


class RejectionRecord(StrictModel):
    date: date
    timestamp: datetime
    reason_code: str
    detail: str
    required_margin: Decimal
    available_buying_power: Decimal


class ProfitWaterfall(StrictModel):
    gross_pnl: Decimal
    brokerage: Decimal
    statutory_charges: Decimal
    slippage_cost: Decimal
    pre_tax_net: Decimal
    estimated_tax: Decimal
    profit_in_bank: Decimal
    roi_on_total_pct: Decimal
    max_drawdown_pct: Decimal
    backup_vault_untouched: bool


class PreflightResult(StrictModel):
    valid: bool
    errors: list[str] = []
    warnings: list[str] = []


class BacktestResult(StrictModel):
    dataset: str
    trades: list[TradeRecord]
    rejections: list[RejectionRecord]
    ambiguous_bars: int
    waterfall: ProfitWaterfall
    final_active_balance: Decimal
    backup_balance: Decimal
