from __future__ import annotations

from datetime import date, datetime, time
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict

ExitReason = Literal["SL", "TP", "EOD"]
SettlementMode = Literal["T0_INTRADAY", "T1_LOCK"]
BrokerageType = Literal["MIN_FLAT_OR_PCT", "PER_SHARE", "FLAT"]

DEFAULT_EFFECTIVE_FROM = date(2020, 1, 1)
CONTEXT_LIMIT = 4_194_304


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TokenBreakdown(StrictModel):
    prompt_tokens: int
    ohlcv_tokens: int
    broker_pdf_tokens: int
    tax_pdf_tokens: int
    catalyst_pdf_tokens: int
    audit_log_tokens: int
    total_tokens: int
    context_limit: int = CONTEXT_LIMIT
    compacted: bool = False

    @property
    def pdf_tokens(self) -> int:
        return self.broker_pdf_tokens + self.tax_pdf_tokens + self.catalyst_pdf_tokens

    @property
    def audit_tokens(self) -> int:
        return self.audit_log_tokens


class MarketProfile(StrictModel):
    id: str = "default"
    version: int = 1
    effective_from: date = DEFAULT_EFFECTIVE_FROM
    name: str = "NSE"
    timezone: str = "Asia/Kolkata"
    currency: str = "INR"
    leverage: Decimal = Decimal("5.0")
    lot_size: int = 1
    settlement: SettlementMode = "T0_INTRADAY"
    entry_after: time = time(9, 15)
    no_new_entry_after: time = time(15, 15)
    square_off: time = time(15, 20)
    stop_monitoring: time = time(15, 30)


class BrokerProfile(StrictModel):
    id: str = "default"
    version: int = 1
    effective_from: date = DEFAULT_EFFECTIVE_FROM
    name: str = "default"
    currency: str = "INR"
    brokerage_type: BrokerageType = "MIN_FLAT_OR_PCT"
    brokerage_flat: Decimal = Decimal("20")
    brokerage_pct: Decimal = Decimal("0.0003")
    per_share_rate: Decimal = Decimal("0")
    per_order_min: Decimal = Decimal("0")
    flat_fee: Decimal = Decimal("0")
    stt_sell_pct: Decimal = Decimal("0.00025")
    stamp_duty_buy_pct: Decimal = Decimal("0.00003")
    exchange_txn_pct: Decimal = Decimal("0.0000297")
    sebi_pct: Decimal = Decimal("0.000001")
    gst_pct: Decimal = Decimal("0.18")
    sec_fee_pct: Decimal = Decimal("0")
    finra_taf_per_share: Decimal = Decimal("0")
    finra_taf_cap: Decimal = Decimal("8.30")


class TaxProfile(StrictModel):
    id: str = "india-speculative"
    version: int = 1
    effective_from: date = DEFAULT_EFFECTIVE_FROM
    name: str = "india-speculative"
    rate: Decimal = Decimal("0.312")


class StrategySpec(StrictModel):
    total_capital: Decimal
    active_capital_pct: Decimal = Decimal("0.5")
    leverage: Decimal | None = None
    daily_max_loss_pct: Decimal = Decimal("0.02")
    sl_points: Decimal = Decimal("10")
    tp_points: Decimal = Decimal("30")
    slippage_pct: Decimal = Decimal("0")


class BacktestRequest(StrictModel):
    dataset: str = "hdfcbank_nov2026_daily.csv"
    yfinance_symbol: str | None = None
    yfinance_interval: str = "1d"
    start_date: date | None = None
    end_date: date | None = None
    market_id: str | None = None
    broker_id: str | None = None
    tax_id: str | None = None
    strategy: StrategySpec
    market: MarketProfile = MarketProfile()
    broker: BrokerProfile = BrokerProfile()
    tax: TaxProfile = TaxProfile()


class ProfileSummary(StrictModel):
    id: str
    name: str
    effective_from: date


class ProfilesResponse(StrictModel):
    markets: list[ProfileSummary]
    brokers: list[ProfileSummary]
    taxes: list[ProfileSummary]
    datasets: list[str]
    pdfs: list[str]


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


class CausalFinding(StrictModel):
    trade_date: date
    outcome: str
    linked_document: str
    evidence_quote: str
    explanation: str


class ABComparison(StrictModel):
    original_result: BacktestResult
    proposed_result: BacktestResult
    profit_in_bank_delta: Decimal
    rejection_count_delta: int
    max_drawdown_delta: Decimal


class ForensicsRequest(StrictModel):
    backtest_request: BacktestRequest
    pdf_paths: list[str]
    extra_ohlcv_datasets: list[str] = []
    max_input_tokens: int = 3_800_000
    reasoning_effort: Literal["low", "high", "max"] = "high"


class ForensicsResponse(StrictModel):
    token_breakdown: TokenBreakdown
    summary: str
    findings: list[CausalFinding]
    proposed_request: BacktestRequest
    repair_notes: list[str]
    ab_comparison: ABComparison
