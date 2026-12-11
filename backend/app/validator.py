from __future__ import annotations

from decimal import Decimal

from app.data.loader import DatasetError, load_bars
from app.engine.portfolio import Portfolio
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
    if strategy.leverage <= ZERO:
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
        bars = load_bars(request.dataset, request.start_date, request.end_date)
    except DatasetError as exc:
        return PreflightResult(valid=False, errors=[str(exc)], warnings=warnings)
    if not bars:
        return PreflightResult(
            valid=False,
            errors=[f"dataset {request.dataset!r} has no bars in the requested date range"],
            warnings=warnings,
        )
    portfolio = Portfolio(strategy)
    if portfolio.qty <= 0:
        warnings.append("position size is zero: daily max loss is smaller than sl_points")
    margin = portfolio.required_margin(bars[0].open)
    if margin > portfolio.active_balance:
        warnings.append(
            f"margin feasibility: first entry at {bars[0].open} requires {margin} margin at "
            f"{strategy.leverage}x, above active capital {portfolio.active_balance}"
        )
    if portfolio.daily_max_loss > portfolio.active_balance:
        warnings.append(
            f"daily max loss {portfolio.daily_max_loss} exceeds active capital "
            f"{portfolio.active_balance}"
        )
    return PreflightResult(valid=True, errors=errors, warnings=warnings)
