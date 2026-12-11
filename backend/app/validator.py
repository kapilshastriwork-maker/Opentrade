from __future__ import annotations

from decimal import Decimal

from app.data.loader import DatasetError
from app.data.profiles import ProfileError, resolve_profiles
from app.engine.portfolio import Portfolio
from app.engine.simulator import load_request_bars
from app.schemas import BacktestRequest, PreflightResult

ZERO = Decimal("0")
ONE = Decimal("1")


def validate_request(request: BacktestRequest) -> PreflightResult:
    errors: list[str] = []
    warnings: list[str] = []
    strategy = request.strategy
    market = request.market
    if (
        request.start_date is not None
        and request.end_date is not None
        and request.end_date < request.start_date
    ):
        errors.append(
            f"invalid date range: end_date {request.end_date} is before start_date "
            f"{request.start_date}"
        )
    if market.no_new_entry_after <= market.entry_after:
        errors.append(
            f"inverted entry schedule: no_new_entry_after ({market.no_new_entry_after}) must be "
            f"after entry_after ({market.entry_after})"
        )
    if market.stop_monitoring <= market.square_off:
        errors.append(
            f"inverted square-off schedule: stop_monitoring ({market.stop_monitoring}) must be "
            f"after square_off ({market.square_off})"
        )
    if strategy.total_capital <= ZERO:
        errors.append("total_capital must be positive")
    if strategy.sl_points <= ZERO:
        errors.append("sl_points must be positive")
    if strategy.tp_points <= ZERO:
        errors.append("tp_points must be positive")
    if strategy.leverage is not None and strategy.leverage <= ZERO:
        errors.append("leverage must be positive")
    if not (ZERO < strategy.active_capital_pct <= ONE):
        errors.append("active_capital_pct must be in (0, 1]")
    if not (ZERO <= strategy.daily_max_loss_pct < ONE):
        errors.append("daily_max_loss_pct must be in [0, 1)")
    if strategy.slippage_pct < ZERO:
        errors.append("slippage_pct must be non-negative")
    if errors:
        return PreflightResult(valid=False, errors=errors, warnings=warnings)
    try:
        bars = load_request_bars(request)
    except DatasetError as exc:
        return PreflightResult(valid=False, errors=[str(exc)], warnings=warnings)
    if not bars:
        return PreflightResult(
            valid=False,
            errors=[f"dataset {request.dataset!r} has no bars in the requested date range"],
            warnings=warnings,
        )
    as_of = request.start_date if request.start_date is not None else bars[0].date
    try:
        resolved_market, resolved_broker, _resolved_tax = resolve_profiles(request, as_of)
    except ProfileError as exc:
        return PreflightResult(valid=False, errors=[str(exc)], warnings=warnings)
    effective_leverage = (
        strategy.leverage if strategy.leverage is not None else resolved_market.leverage
    )
    if effective_leverage <= ZERO:
        return PreflightResult(
            valid=False,
            errors=[f"effective leverage must be positive, got {effective_leverage}"],
            warnings=warnings,
        )
    if resolved_market.currency != resolved_broker.currency:
        warnings.append(
            f"currency mismatch: market {resolved_market.id} is {resolved_market.currency} but "
            f"broker {resolved_broker.id} is {resolved_broker.currency}"
        )
    portfolio = Portfolio(strategy, resolved_market)
    if portfolio.raw_qty <= 0:
        warnings.append("position size is zero: daily max loss is smaller than sl_points")
    elif portfolio.qty <= 0:
        warnings.append(
            f"position size rounds to zero lots: raw quantity {portfolio.raw_qty} with lot_size "
            f"{resolved_market.lot_size} will reject every entry"
        )
    margin = portfolio.required_margin(bars[0].open)
    if margin > portfolio.active_balance:
        warnings.append(
            f"margin feasibility: first entry at {bars[0].open} requires {margin} margin at "
            f"{effective_leverage}x, above active capital {portfolio.active_balance}"
        )
    if portfolio.daily_max_loss > portfolio.active_balance:
        warnings.append(
            f"daily max loss {portfolio.daily_max_loss} exceeds active capital "
            f"{portfolio.active_balance}"
        )
    if resolved_market.settlement == "T1_LOCK":
        warnings.append(
            f"market {resolved_market.id} settles T+1: every same-day round-trip will be "
            "rejected with T1_SETTLEMENT_LOCK"
        )
    return PreflightResult(valid=True, errors=errors, warnings=warnings)
