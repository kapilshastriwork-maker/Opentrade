from __future__ import annotations

from datetime import date, datetime
from decimal import ROUND_FLOOR, Decimal

from app.schemas import MarketProfile, RejectionRecord, StrategySpec


class Portfolio:
    """Capital book for one backtest: active trading capital plus an untouched backup vault."""

    def __init__(self, strategy: StrategySpec, market: MarketProfile | None = None) -> None:
        self._market = market if market is not None else MarketProfile()
        self._strategy = strategy
        if strategy.sl_points <= 0:
            raise ValueError("sl_points must be positive to size positions")
        self._leverage = (
            strategy.leverage if strategy.leverage is not None else self._market.leverage
        )
        if self._leverage <= 0:
            raise ValueError("leverage must be positive")
        if self._market.lot_size < 1:
            raise ValueError("market lot_size must be at least 1")
        self._active_balance = strategy.total_capital * strategy.active_capital_pct
        self._backup_balance = strategy.total_capital - self._active_balance
        self._daily_max_loss = strategy.total_capital * strategy.daily_max_loss_pct
        self._raw_qty = int(
            (self._daily_max_loss / strategy.sl_points).to_integral_value(rounding=ROUND_FLOOR)
        )
        self._qty = (self._raw_qty // self._market.lot_size) * self._market.lot_size
        self._current_day: date | None = None
        self._day_pnl = Decimal("0")

    @property
    def active_balance(self) -> Decimal:
        return self._active_balance

    @property
    def backup_balance(self) -> Decimal:
        return self._backup_balance

    @property
    def qty(self) -> int:
        return self._qty

    @property
    def raw_qty(self) -> int:
        return self._raw_qty

    @property
    def leverage(self) -> Decimal:
        return self._leverage

    @property
    def daily_max_loss(self) -> Decimal:
        return self._daily_max_loss

    @property
    def day_pnl(self) -> Decimal:
        return self._day_pnl

    @property
    def backup_vault_untouched(self) -> bool:
        return True

    def start_session(self, day: date) -> None:
        if self._current_day != day:
            self._current_day = day
            self._day_pnl = Decimal("0")

    def required_margin(self, entry_price: Decimal) -> Decimal:
        return entry_price * Decimal(self._qty) / self._leverage

    def check_entry(
        self,
        *,
        day: date,
        timestamp: datetime,
        entry_price: Decimal,
    ) -> RejectionRecord | None:
        self.start_session(day)
        margin = self.required_margin(entry_price)
        if self._raw_qty <= 0:
            return RejectionRecord(
                date=day,
                timestamp=timestamp,
                reason_code="ZERO_QTY",
                detail="position size is zero: daily max loss is smaller than sl_points",
                required_margin=margin,
                available_buying_power=self._active_balance,
            )
        if self._qty <= 0:
            return RejectionRecord(
                date=day,
                timestamp=timestamp,
                reason_code="LOT_SIZE_ROUNDED_TO_ZERO",
                detail=(
                    f"raw quantity {self._raw_qty} rounds to zero lots with lot_size "
                    f"{self._market.lot_size} (market {self._market.id})"
                ),
                required_margin=margin,
                available_buying_power=self._active_balance,
            )
        if self._market.settlement == "T1_LOCK":
            return RejectionRecord(
                date=day,
                timestamp=timestamp,
                reason_code="T1_SETTLEMENT_LOCK",
                detail=(
                    f"market {self._market.id} settles T+1: a same-day open+close round-trip "
                    "is forbidden for newly bought shares"
                ),
                required_margin=margin,
                available_buying_power=self._active_balance,
            )
        if margin > self._active_balance:
            return RejectionRecord(
                date=day,
                timestamp=timestamp,
                reason_code="INSUFFICIENT_MARGIN",
                detail=(
                    f"required margin {margin} at {self._leverage}x leverage exceeds "
                    f"active buying power {self._active_balance}"
                ),
                required_margin=margin,
                available_buying_power=self._active_balance,
            )
        worst_case_day_pnl = self._day_pnl - Decimal(self._qty) * self._strategy.sl_points
        if worst_case_day_pnl < -self._daily_max_loss:
            return RejectionRecord(
                date=day,
                timestamp=timestamp,
                reason_code="DAILY_LOSS_LIMIT",
                detail=(
                    f"next stop-loss would take day PnL to {worst_case_day_pnl}, beyond the "
                    f"daily max loss {-self._daily_max_loss}"
                ),
                required_margin=margin,
                available_buying_power=self._active_balance,
            )
        return None

    def apply_result(self, net_pnl: Decimal) -> None:
        self._active_balance += net_pnl
        self._day_pnl += net_pnl
