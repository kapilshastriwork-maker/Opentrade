"use client";

import { Clock, FileText, Loader2, ScanSearch } from "lucide-react";

import { ContextmaxMeter } from "@/components/ContextmaxMeter";
import type {
  ForensicsResponse,
  ReasoningEffort,
  TokenBreakdown,
} from "@/lib/api";
import { formatMoney, formatPct, formatSignedMoney } from "@/lib/format";

interface ForensicsPanelProps {
  pdfs: string[];
  selectedPdfs: string[];
  onTogglePdf: (name: string) => void;
  reasoningEffort: ReasoningEffort;
  onReasoningChange: (effort: ReasoningEffort) => void;
  tokenBreakdown: TokenBreakdown | null;
  forensics: ForensicsResponse | null;
  onRun: () => void;
  running: boolean;
  elapsedSeconds: number;
  currency: string;
}

const EFFORTS: ReasoningEffort[] = ["low", "high", "max"];

export function ForensicsPanel({
  pdfs,
  selectedPdfs,
  onTogglePdf,
  reasoningEffort,
  onReasoningChange,
  tokenBreakdown,
  forensics,
  onRun,
  running,
  elapsedSeconds,
  currency,
}: ForensicsPanelProps) {
  const comparison = forensics?.ab_comparison ?? null;
  return (
    <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
      <header className="mb-4 flex items-center justify-between gap-4">
        <h2 className="text-sm font-semibold uppercase tracking-widest text-slate-400">
          Contextmaxxing Forensics
        </h2>
        <span className="text-xs text-slate-500">Zero-RAG · one 4M request</span>
      </header>

      <ContextmaxMeter breakdown={tokenBreakdown} />

      <div className="mt-3 grid gap-3 sm:grid-cols-2">
        <div className="rounded-xl border border-slate-800 bg-slate-950/50 p-3">
          <p className="mb-2 flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-widest text-slate-500">
            <FileText className="h-3 w-3" aria-hidden /> Documents
          </p>
          <ul className="space-y-1">
            {pdfs.map((pdf) => (
              <li key={pdf}>
                <label className="flex items-center gap-2 text-xs text-slate-300">
                  <input
                    type="checkbox"
                    checked={selectedPdfs.includes(pdf)}
                    onChange={() => onTogglePdf(pdf)}
                    className="h-3.5 w-3.5 accent-emerald-500"
                  />
                  {pdf}
                </label>
              </li>
            ))}
          </ul>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-950/50 p-3">
          <p className="mb-2 text-[10px] font-semibold uppercase tracking-widest text-slate-500">
            Reasoning Effort
          </p>
          <div className="flex gap-1">
            {EFFORTS.map((effort) => (
              <button
                key={effort}
                type="button"
                onClick={() => onReasoningChange(effort)}
                className={`flex-1 rounded-lg border px-2 py-1 text-xs uppercase transition ${
                  reasoningEffort === effort
                    ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-300"
                    : "border-slate-700 text-slate-400 hover:text-slate-200"
                }`}
              >
                {effort}
              </button>
            ))}
          </div>
          <p className="mt-2 text-[10px] leading-relaxed text-slate-500">
            Reasoning is never disabled. Max can read the whole 4M-token context.
          </p>
        </div>
      </div>

      <button
        type="button"
        onClick={onRun}
        disabled={running}
        className="mt-3 inline-flex w-full items-center justify-center gap-2 rounded-lg border border-fuchsia-500/40 bg-fuchsia-500/10 px-3 py-2 text-sm font-semibold text-fuchsia-200 transition hover:bg-fuchsia-500/20 disabled:cursor-not-allowed disabled:opacity-50"
      >
        {running ? (
          <Loader2 className="h-4 w-4 animate-spin" aria-hidden />
        ) : (
          <ScanSearch className="h-4 w-4" aria-hidden />
        )}
        Run 4M-Context Savant Forensics
      </button>
      {running && (
        <p className="mt-2 flex items-center gap-1.5 text-[11px] text-slate-400">
          <Clock className="h-3 w-3" aria-hidden />
          Elapsed {elapsedSeconds}s · Savant is reading candles, PDFs and audit logs. First
          token can take 10-45s.
        </p>
      )}

      {forensics !== null && (
        <div className="mt-4 space-y-3">
          <div className="rounded-xl border border-violet-500/30 bg-violet-500/10 p-3 text-xs text-violet-100">
            <p className="mb-1 text-[10px] font-semibold uppercase tracking-widest text-violet-300">
              Savant Summary
            </p>
            <p className="leading-relaxed">{forensics.summary}</p>
          </div>

          {comparison !== null && (
            <div className="rounded-xl border border-slate-800 bg-slate-950/50 p-3">
              <h3 className="mb-2 text-xs font-semibold uppercase tracking-widest text-slate-400">
                A/B Profit-in-the-Bank
              </h3>
              <table className="w-full text-left text-xs">
                <thead className="text-[10px] uppercase tracking-wider text-slate-500">
                  <tr>
                    <th className="py-1">Metric</th>
                    <th className="py-1 text-right">Original</th>
                    <th className="py-1 text-right">Savant-Refined</th>
                    <th className="py-1 text-right">Delta</th>
                  </tr>
                </thead>
                <tbody className="font-mono">
                  <tr className="border-t border-slate-800">
                    <td className="py-1.5 text-slate-400">Profit in Bank</td>
                    <td className="py-1.5 text-right text-slate-300">
                      {formatMoney(comparison.original_result.waterfall.profit_in_bank, currency)}
                    </td>
                    <td className="py-1.5 text-right text-slate-300">
                      {formatMoney(comparison.proposed_result.waterfall.profit_in_bank, currency)}
                    </td>
                    <td
                      className={`py-1.5 text-right ${
                        comparison.profit_in_bank_delta >= 0
                          ? "text-emerald-300"
                          : "text-rose-300"
                      }`}
                    >
                      {formatSignedMoney(comparison.profit_in_bank_delta, currency)}
                    </td>
                  </tr>
                  <tr className="border-t border-slate-800">
                    <td className="py-1.5 text-slate-400">Rejections</td>
                    <td className="py-1.5 text-right text-slate-300">
                      {comparison.original_result.rejections.length}
                    </td>
                    <td className="py-1.5 text-right text-slate-300">
                      {comparison.proposed_result.rejections.length}
                    </td>
                    <td className="py-1.5 text-right text-slate-300">
                      {comparison.rejection_count_delta > 0 ? "+" : ""}
                      {comparison.rejection_count_delta}
                    </td>
                  </tr>
                  <tr className="border-t border-slate-800">
                    <td className="py-1.5 text-slate-400">Max Drawdown</td>
                    <td className="py-1.5 text-right text-slate-300">
                      {formatPct(comparison.original_result.waterfall.max_drawdown_pct)}
                    </td>
                    <td className="py-1.5 text-right text-slate-300">
                      {formatPct(comparison.proposed_result.waterfall.max_drawdown_pct)}
                    </td>
                    <td className="py-1.5 text-right text-slate-300">
                      {formatPct(comparison.max_drawdown_delta)}
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
          )}

          {forensics.findings.length > 0 && (
            <div className="space-y-2">
              {forensics.findings.map((finding) => (
                <article
                  key={`${finding.trade_date}-${finding.linked_document}`}
                  className="rounded-xl border border-slate-800 bg-slate-950/50 p-3 text-xs"
                >
                  <div className="mb-1 flex flex-wrap items-center gap-2">
                    <span className="rounded-full border border-sky-500/30 bg-sky-500/10 px-2 py-0.5 font-mono text-[10px] text-sky-300">
                      {finding.trade_date}
                    </span>
                    <span className="rounded-full border border-slate-600 px-2 py-0.5 text-[10px] uppercase text-slate-300">
                      {finding.outcome}
                    </span>
                    <span className="ml-auto text-[10px] text-slate-500">
                      {finding.linked_document}
                    </span>
                  </div>
                  <blockquote className="border-l-2 border-slate-700 pl-2 italic text-slate-400">
                    {finding.evidence_quote}
                  </blockquote>
                  <p className="mt-1 text-slate-300">{finding.explanation}</p>
                </article>
              ))}
            </div>
          )}

          {forensics.repair_notes.length > 0 && (
            <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 p-3 text-xs text-amber-200">
              <p className="mb-1 font-semibold">Proposed request auto-repaired:</p>
              <ul className="list-disc space-y-0.5 pl-4">
                {forensics.repair_notes.map((note) => (
                  <li key={note}>{note}</li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
