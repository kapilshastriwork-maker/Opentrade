from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from app.schemas import BrokerProfile

PAISE = Decimal("0.01")
ZERO = Decimal("0")


def _money(value: Decimal) -> Decimal:
    return value.quantize(PAISE, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class ChargeBreakdown:
    brokerage: Decimal
    stt: Decimal
    stamp_duty: Decimal
    exchange_txn: Decimal
    sebi: Decimal
    gst: Decimal
    sec_fee: Decimal
    finra_taf: Decimal
    total: Decimal

    @property
    def statutory(self) -> Decimal:
        return (
            self.stt
            + self.stamp_duty
            + self.exchange_txn
            + self.sebi
            + self.gst
            + self.sec_fee
            + self.finra_taf
        )


def _brokerage_leg(turnover: Decimal, qty: int, broker: BrokerProfile) -> Decimal:
    if broker.brokerage_type == "PER_SHARE":
        return max(broker.per_order_min, broker.per_share_rate * Decimal(qty))
    if broker.brokerage_type == "FLAT":
        return broker.flat_fee
    return min(broker.brokerage_flat, turnover * broker.brokerage_pct)


def compute_charges(
    buy_value: Decimal,
    sell_value: Decimal,
    broker: BrokerProfile,
    qty: int,
) -> ChargeBreakdown:
    turnover = buy_value + sell_value
    brokerage = _money(
        _brokerage_leg(buy_value, qty, broker) + _brokerage_leg(sell_value, qty, broker)
    )
    stt = _money(sell_value * broker.stt_sell_pct)
    stamp_duty = _money(buy_value * broker.stamp_duty_buy_pct)
    exchange_txn = _money(turnover * broker.exchange_txn_pct)
    sebi = _money(turnover * broker.sebi_pct)
    gst = _money((brokerage + exchange_txn + sebi) * broker.gst_pct)
    sec_fee = _money(sell_value * broker.sec_fee_pct)
    finra_taf = _money(
        min(broker.finra_taf_cap, broker.finra_taf_per_share * Decimal(qty))
        if broker.finra_taf_per_share > ZERO
        else ZERO
    )
    total = brokerage + stt + stamp_duty + exchange_txn + sebi + gst + sec_fee + finra_taf
    return ChargeBreakdown(
        brokerage=brokerage,
        stt=stt,
        stamp_duty=stamp_duty,
        exchange_txn=exchange_txn,
        sebi=sebi,
        gst=gst,
        sec_fee=sec_fee,
        finra_taf=finra_taf,
        total=total,
    )
