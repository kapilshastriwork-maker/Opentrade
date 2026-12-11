from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal

from app.data.loader import Bar, load_bars, load_yfinance_ohlcv
from app.data.profiles import resolve_profiles
from app.engine.fees import compute_charges
from app.engine.portfolio import Portfolio
from app.engine.taxes import apply_period_tax
from app.schemas import BacktestRequest, BacktestResult, ExitReason, RejectionRecord, TradeRecord

PAISE = Decimal("0.01")
HUNDRED = Decimal("100")
ONE = Decimal("1")


def _money(value: Decimal) -> Decimal:
    return value.quantize(PAISE, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class ExitDecision:
    exit_reason: ExitReason
    exit_price: Decimal
    is_ambiguous: bool
    worst_price: Decimal
    best_price: Decimal


def load_request_bars(request: BacktestRequest) -> list[Bar]:
    if request.yfinance_symbol is not None:
        return load_yfinance_ohlcv(
            request.yfinance_symbol,
            request.start_date,
            request.end_date,
            request.yfinance_interval,
        )
    return load_bars(request.dataset, request.start_date, request.end_date)


def _resolve_exit(bar: Bar, sl_points: Decimal, tp_points: Decimal) -> ExitDecision:
    stop_loss_price = bar.open - sl_points
    take_profit_price = bar.open + tp_points
    sl_hit = (bar.open - bar.low) >= sl_points
    tp_hit = (bar.high - bar.open) >= tp_points
    if sl_hit and tp_hit:
        return ExitDecision(
            exit_reason="SL",
            exit_price=stop_loss_price,
            is_ambiguous=True,
            worst_price=stop_loss_price,
            best_price=take_profit_price,
        )
    if sl_hit:
        return ExitDecision(
            exit_reason="SL",
            exit_price=stop_loss_price,
            is_ambiguous=False,
            worst_price=stop_loss_price,
            best_price=stop_loss_price,
        )
    if tp_hit:
        return ExitDecision(
            exit_reason="TP",
            exit_price=take_profit_price,
            is_ambiguous=False,
            worst_price=take_profit_price,
            best_price=take_profit_price,
        )
    return ExitDecision(
        exit_reason="EOD",
        exit_price=bar.close,
        is_ambiguous=False,
        worst_price=bar.close,
        best_price=bar.close,
    )


def run_backtest(request: BacktestRequest) -> BacktestResult:
    bars = load_request_bars(request)
    if not bars:
        raise ValueError(f"dataset {request.dataset!r} has no bars in the requested date range")
    as_of = request.start_date if request.start_date is not None else bars[0].date
    market, broker, tax = resolve_profiles(request, as_of)
    strategy = request.strategy
    portfolio = Portfolio(strategy, market)
    trades: list[TradeRecord] = []
    rejections: list[RejectionRecord] = []
    total_gross = Decimal("0")
    total_brokerage = Decimal("0")
    total_statutory = Decimal("0")
    total_slippage = Decimal("0")
    ambiguous_bars = 0
    peak_equity = portfolio.active_balance
    max_drawdown_pct = Decimal("0")
    for bar in bars:
        portfolio.start_session(bar.date)
        timestamp = datetime.combine(bar.date, market.entry_after)
        rejection = portfolio.check_entry(
            day=bar.date,
            timestamp=timestamp,
            entry_price=bar.open,
        )
        if rejection is not None:
            rejections.append(rejection)
            continue
        qty = portfolio.qty
        decision = _resolve_exit(bar, strategy.sl_points, strategy.tp_points)
        entry_fill = bar.open * (ONE + strategy.slippage_pct)
        exit_fill = decision.exit_price * (ONE - strategy.slippage_pct)
        gross_pnl = _money((decision.exit_price - bar.open) * Decimal(qty))
        charges = compute_charges(entry_fill * qty, exit_fill * qty, broker, qty)
        slippage_cost = _money(
            (entry_fill - bar.open + decision.exit_price - exit_fill) * Decimal(qty)
        )
        net_pnl = _money(gross_pnl - charges.total - slippage_cost)
        if decision.is_ambiguous:
            ambiguous_bars += 1
            worst_pnl = _money((decision.worst_price - bar.open) * Decimal(qty))
            best_pnl = _money((decision.best_price - bar.open) * Decimal(qty))
        else:
            worst_pnl = gross_pnl
            best_pnl = gross_pnl
        trades.append(
            TradeRecord(
                date=bar.date,
                entry_price=_money(entry_fill),
                exit_price=_money(exit_fill),
                exit_reason=decision.exit_reason,
                qty=qty,
                gross_pnl=gross_pnl,
                charges=charges.total,
                net_pnl=net_pnl,
                is_ambiguous_bar=decision.is_ambiguous,
                ambiguous_worst_pnl=worst_pnl,
                ambiguous_best_pnl=best_pnl,
            )
        )
        portfolio.apply_result(net_pnl)
        total_gross += gross_pnl
        total_brokerage += charges.brokerage
        total_statutory += charges.statutory
        total_slippage += slippage_cost
        equity = portfolio.active_balance
        peak_equity = max(peak_equity, equity)
        if peak_equity > 0:
            drawdown_pct = (peak_equity - equity) / peak_equity * HUNDRED
            max_drawdown_pct = max(max_drawdown_pct, drawdown_pct)
    waterfall = apply_period_tax(
        gross_pnl=total_gross,
        brokerage=total_brokerage,
        statutory_charges=total_statutory,
        slippage_cost=total_slippage,
        total_capital=strategy.total_capital,
        max_drawdown_pct=max_drawdown_pct,
        tax=tax,
        backup_vault_untouched=portfolio.backup_vault_untouched,
    )
    dataset_name = (
        request.dataset
        if request.yfinance_symbol is None
        else f"yfinance:{request.yfinance_symbol}"
    )
    return BacktestResult(
        dataset=dataset_name,
        trades=trades,
        rejections=rejections,
        ambiguous_bars=ambiguous_bars,
        waterfall=waterfall,
        final_active_balance=_money(portfolio.active_balance),
        backup_balance=_money(portfolio.backup_balance),
    )
