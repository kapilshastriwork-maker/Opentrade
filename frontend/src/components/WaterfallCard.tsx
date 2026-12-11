import { ShieldCheck } from "lucide-react";

import type { ProfitWaterfall } from "@/lib/api";
import { formatMoney, formatPct } from "@/lib/format";

interface WaterfallCardProps {
  waterfall: ProfitWaterfall | null;
  currency: string;
  backupBalance: number;
}

interface WaterfallRow {
  label: string;
  value: number;
  kind: "in" | "out" | "subtotal" | "final";
}

const PREFIX: Record<WaterfallRow["kind"], string> = {
  in: "",
  out: "−",
  subtotal: "=",
  final: "=",
};

const VALUE_STYLES: Record<WaterfallRow["kind"], string> = {
  in: "text-slate-200",
  out: "text-rose-300",
  subtotal: "text-slate-300",
  final: "text-emerald-300",
};

function buildRows(waterfall: ProfitWaterfall): WaterfallRow[] {
  return [
    { label: "Gross P&L", value: waterfall.gross_pnl, kind: "in" },
    { label: "Brokerage", value: -waterfall.brokerage, kind: "out" },
    { label: "Statutory Charges", value: -waterfall.statutory_charges, kind: "out" },
    { label: "Slippage", value: -waterfall.slippage_cost, kind: "out" },
    { label: "Pre-Tax Net", value: waterfall.pre_tax_net, kind: "subtotal" },
    { label: "Income Tax", value: -waterfall.estimated_tax, kind: "out" },
    { label: "Net Profit in the Bank", value: waterfall.profit_in_bank, kind: "final" },
  ];
}

export function WaterfallCard({ waterfall, currency, backupBalance }: WaterfallCardProps) {
  return (
    <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
      <header className="mb-4 flex items-center justify-between gap-4">
        <h2 className="text-sm font-semibold uppercase tracking-widest text-slate-400">
          Profit in the Bank
        </h2>
        {waterfall !== null && (
          <div className="flex gap-2 text-xs">
            <span className="rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 text-emerald-300">
              ROI {formatPct(waterfall.roi_on_total_pct)}
            </span>
            <span className="rounded-full border border-rose-500/30 bg-rose-500/10 px-2 py-0.5 text-rose-300">
              Max DD {formatPct(waterfall.max_drawdown_pct)}
            </span>
          </div>
        )}
      </header>
      {waterfall === null ? (
        <p className="py-8 text-center text-sm text-slate-500">
          Run a backtest to see the profit waterfall.
        </p>
      ) : (
        <>
          <dl className="divide-y divide-slate-800/70">
            {buildRows(waterfall).map((row) => (
              <div
                key={row.label}
                className={`flex items-center justify-between py-2 ${
                  row.kind === "final" ? "text-base font-semibold" : "text-sm"
                }`}
              >
                <dt className="text-slate-400">
                  <span className="mr-2 inline-block w-3 text-slate-500">{PREFIX[row.kind]}</span>
                  {row.label}
                </dt>
                <dd className={`font-mono ${VALUE_STYLES[row.kind]}`}>
                  {formatMoney(row.value, currency)}
                </dd>
              </div>
            ))}
          </dl>
          <div className="mt-4 flex items-center gap-2 rounded-xl border border-emerald-500/30 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-300">
            <ShieldCheck className="h-4 w-4 shrink-0" aria-hidden />
            <span>
              Backup Vault Untouched ({formatMoney(backupBalance, currency)} Safe)
            </span>
          </div>
        </>
      )}
    </section>
  );
}
