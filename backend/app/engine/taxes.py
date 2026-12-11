from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from app.schemas import ProfitWaterfall, TaxProfile

PAISE = Decimal("0.01")
HUNDRED = Decimal("100")


def _money(value: Decimal) -> Decimal:
    return value.quantize(PAISE, rounding=ROUND_HALF_UP)


def apply_period_tax(
    *,
    gross_pnl: Decimal,
    brokerage: Decimal,
    statutory_charges: Decimal,
    slippage_cost: Decimal,
    total_capital: Decimal,
    max_drawdown_pct: Decimal,
    tax: TaxProfile,
    backup_vault_untouched: bool,
) -> ProfitWaterfall:
    pre_tax_net = _money(gross_pnl - brokerage - statutory_charges - slippage_cost)
    estimated_tax = (
        _money(pre_tax_net * tax.speculative_rate) if pre_tax_net > 0 else Decimal("0.00")
    )
    profit_in_bank = _money(pre_tax_net - estimated_tax)
    roi_on_total_pct = (
        _money(profit_in_bank / total_capital * HUNDRED) if total_capital > 0 else Decimal("0.00")
    )
    return ProfitWaterfall(
        gross_pnl=_money(gross_pnl),
        brokerage=_money(brokerage),
        statutory_charges=_money(statutory_charges),
        slippage_cost=_money(slippage_cost),
        pre_tax_net=pre_tax_net,
        estimated_tax=estimated_tax,
        profit_in_bank=profit_in_bank,
        roi_on_total_pct=roi_on_total_pct,
        max_drawdown_pct=_money(max_drawdown_pct),
        backup_vault_untouched=backup_vault_untouched,
    )
