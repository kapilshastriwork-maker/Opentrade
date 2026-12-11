"use client";

import { useState } from "react";

import type { BacktestResult, RejectionRecord, TradeRecord } from "@/lib/api";
import { formatMoney } from "@/lib/format";

interface AuditLogsProps {
  result: BacktestResult | null;
  currency: string;
}

type Tab = "trades" | "rejections";

const EXIT_STYLES: Record<string, string> = {
  SL: "border-rose-500/30 bg-rose-500/10 text-rose-300",
  TP: "border-emerald-500/30 bg-emerald-500/10 text-emerald-300",
  EOD: "border-sky-500/30 bg-sky-500/10 text-sky-300",
};

const REASON_STYLES: Record<string, string> = {
  INSUFFICIENT_MARGIN: "border-amber-500/30 bg-amber-500/10 text-amber-300",
  LOT_SIZE_ROUNDED_TO_ZERO: "border-violet-500/30 bg-violet-500/10 text-violet-300",
  T1_SETTLEMENT_LOCK: "border-orange-500/30 bg-orange-500/10 text-orange-300",
  DAILY_LOSS_LIMIT: "border-rose-500/30 bg-rose-500/10 text-rose-300",
  ZERO_QTY: "border-slate-500/30 bg-slate-500/10 text-slate-300",
};

function Badge({ label, className }: { label: string; className: string }) {
  return (
    <span
      className={`inline-block rounded-full border px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide ${className}`}
    >
      {label}
    </span>
  );
}

function TradeTable({ trades, currency }: { trades: TradeRecord[]; currency: string }) {
  if (trades.length === 0) {
    return (
      <p className="py-8 text-center text-sm text-slate-500">
        No trades executed for this configuration.
      </p>
    );
  }
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[760px] text-left text-xs">
        <thead className="text-[10px] uppercase tracking-wider text-slate-500">
          <tr>
            <th className="px-2 py-2">Date</th>
            <th className="px-2 py-2">Entry / Exit</th>
            <th className="px-2 py-2">Exit</th>
            <th className="px-2 py-2 text-right">Qty</th>
            <th className="px-2 py-2 text-right">Gross</th>
            <th className="px-2 py-2 text-right">Charges</th>
            <th className="px-2 py-2 text-right">Net P&amp;L</th>
            <th className="px-2 py-2">Flags</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-800/70 font-mono">
          {trades.map((trade) => (
            <tr key={`${trade.date}-${trade.entry_price}`} className="hover:bg-slate-800/30">
              <td className="px-2 py-2 text-slate-300">{trade.date}</td>
              <td className="px-2 py-2 text-slate-400">
                {formatMoney(trade.entry_price, currency)} →{" "}
                {formatMoney(trade.exit_price, currency)}
              </td>
              <td className="px-2 py-2">
                <Badge
                  label={trade.exit_reason}
                  className={EXIT_STYLES[trade.exit_reason] ?? "border-slate-600 text-slate-300"}
                />
              </td>
              <td className="px-2 py-2 text-right text-slate-300">{trade.qty}</td>
              <td
                className={`px-2 py-2 text-right ${
                  trade.gross_pnl >= 0 ? "text-emerald-300" : "text-rose-300"
                }`}
              >
                {formatMoney(trade.gross_pnl, currency)}
              </td>
              <td className="px-2 py-2 text-right text-amber-300">
                {formatMoney(trade.charges, currency)}
              </td>
              <td
                className={`px-2 py-2 text-right font-semibold ${
                  trade.net_pnl >= 0 ? "text-emerald-300" : "text-rose-300"
                }`}
              >
                {formatMoney(trade.net_pnl, currency)}
              </td>
              <td className="px-2 py-2">
                {trade.is_ambiguous_bar && (
                  <div className="flex flex-col gap-1">
                    <Badge
                      label="Ambiguous"
                      className="border-fuchsia-500/30 bg-fuchsia-500/10 text-fuchsia-300"
                    />
                    <span className="text-[10px] text-slate-500">
                      worst {formatMoney(trade.ambiguous_worst_pnl, currency)} / best{" "}
                      {formatMoney(trade.ambiguous_best_pnl, currency)}
                    </span>
                  </div>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function RejectionTable({
  rejections,
  currency,
}: {
  rejections: RejectionRecord[];
  currency: string;
}) {
  if (rejections.length === 0) {
    return (
      <p className="py-8 text-center text-sm text-slate-500">
        No rejections: every signal was executable.
      </p>
    );
  }
  return (
    <div className="max-h-[420px] overflow-y-auto">
      <ul className="space-y-2">
        {rejections.map((rejection) => (
          <li
            key={`${rejection.date}-${rejection.reason_code}`}
            className="rounded-xl border border-slate-800 bg-slate-950/50 px-3 py-2"
          >
            <div className="flex flex-wrap items-center gap-2">
              <Badge
                label={rejection.reason_code}
                className={REASON_STYLES[rejection.reason_code] ?? "border-slate-600 text-slate-300"}
              />
              <span className="font-mono text-xs text-slate-400">{rejection.date}</span>
              <span className="ml-auto font-mono text-[10px] text-slate-500">
                required {formatMoney(rejection.required_margin, currency)} · available{" "}
                {formatMoney(rejection.available_buying_power, currency)}
              </span>
            </div>
            <p className="mt-1 text-xs text-slate-400">{rejection.detail}</p>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function AuditLogs({ result, currency }: AuditLogsProps) {
  const [tab, setTab] = useState<Tab>("trades");
  const trades = result?.trades ?? [];
  const rejections = result?.rejections ?? [];
  return (
    <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
      <header className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-sm font-semibold uppercase tracking-widest text-slate-400">
          Audit Logs
        </h2>
        <div className="flex gap-2">
          <button
            type="button"
            onClick={() => setTab("trades")}
            className={`rounded-full border px-3 py-1 text-xs transition ${
              tab === "trades"
                ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-300"
                : "border-slate-700 text-slate-400 hover:text-slate-200"
            }`}
          >
            Trade Log ({trades.length})
          </button>
          <button
            type="button"
            onClick={() => setTab("rejections")}
            className={`rounded-full border px-3 py-1 text-xs transition ${
              tab === "rejections"
                ? "border-amber-500/40 bg-amber-500/10 text-amber-300"
                : "border-slate-700 text-slate-400 hover:text-slate-200"
            }`}
          >
            Rejection Audit ({rejections.length})
          </button>
        </div>
      </header>
      {tab === "trades" ? (
        <TradeTable trades={trades} currency={currency} />
      ) : (
        <RejectionTable rejections={rejections} currency={currency} />
      )}
    </section>
  );
}
