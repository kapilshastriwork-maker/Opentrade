"use client";

import type { ReactNode } from "react";
import {
  CheckCircle2,
  Loader2,
  Play,
  Sparkles,
  XCircle,
} from "lucide-react";

import type { PreflightResult, ProfilesResponse } from "@/lib/api";
import type { TerminalForm } from "@/lib/presets";

interface StrategyWorkbenchProps {
  profiles: ProfilesResponse | null;
  form: TerminalForm;
  onFormChange: (patch: Partial<TerminalForm>) => void;
  prompt: string;
  onPromptChange: (value: string) => void;
  onCompile: () => void;
  compiling: boolean;
  compileNotes: string[];
  preflight: PreflightResult | null;
  onRun: () => void;
  busy: boolean;
}

const FALLBACK_DATASETS = ["hdfcbank_nov2026_daily.csv", "nifty50_nov2026_daily.csv"];
const FALLBACK_MARKETS = ["nse_equity", "nse_fo", "us_equity", "china_sse"];
const FALLBACK_BROKERS = ["zerodha_india", "groww_india", "upstox_india", "ibkr_us"];
const FALLBACK_TAXES = ["india_fy26", "usa_irs", "uae_zero"];

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="flex flex-col gap-1 text-xs text-slate-400">
      {label}
      {children}
    </label>
  );
}

const CONTROL_CLASS =
  "rounded-lg border border-slate-700 bg-slate-950 px-2 py-1.5 text-sm text-slate-200 outline-none focus:border-emerald-500/60";

function SelectField({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: string;
  options: string[];
  onChange: (value: string) => void;
}) {
  return (
    <Field label={label}>
      <select
        value={value}
        onChange={(event) => onChange(event.target.value)}
        className={CONTROL_CLASS}
      >
        {options.map((option) => (
          <option key={option} value={option}>
            {option}
          </option>
        ))}
      </select>
    </Field>
  );
}

function NumberField({
  label,
  value,
  step,
  onChange,
}: {
  label: string;
  value: number;
  step: number;
  onChange: (value: number) => void;
}) {
  return (
    <Field label={label}>
      <input
        type="number"
        min={0}
        step={step}
        value={value}
        onChange={(event) => onChange(Number(event.target.value))}
        className={CONTROL_CLASS}
      />
    </Field>
  );
}

function preflightBannerClass(preflight: PreflightResult | null): string {
  if (preflight === null) {
    return "border-slate-700 bg-slate-950/50 text-slate-300";
  }
  if (!preflight.valid) {
    return "border-rose-500/30 bg-rose-500/10 text-rose-200";
  }
  if (preflight.warnings.length > 0) {
    return "border-amber-500/30 bg-amber-500/10 text-amber-200";
  }
  return "border-emerald-500/30 bg-emerald-500/10 text-emerald-200";
}

function PreflightBanner({ preflight }: { preflight: PreflightResult | null }) {
  return (
    <div className={`mt-4 rounded-xl border px-3 py-2 text-xs ${preflightBannerClass(preflight)}`}>
      {preflight === null ? (
        <p>Pre-flight has not run yet.</p>
      ) : (
        <>
          <p className="flex items-center gap-2 font-semibold">
            {preflight.valid ? (
              <CheckCircle2 className="h-4 w-4" aria-hidden />
            ) : (
              <XCircle className="h-4 w-4" aria-hidden />
            )}
            {preflight.valid ? "Pre-flight OK" : "Pre-flight failed"}
          </p>
          {preflight.errors.length > 0 && (
            <ul className="mt-1 list-disc space-y-0.5 pl-5 text-rose-300">
              {preflight.errors.map((error) => (
                <li key={error}>{error}</li>
              ))}
            </ul>
          )}
          {preflight.warnings.length > 0 && (
            <ul className="mt-1 list-disc space-y-0.5 pl-5 text-amber-300">
              {preflight.warnings.map((warning) => (
                <li key={warning}>{warning}</li>
              ))}
            </ul>
          )}
        </>
      )}
    </div>
  );
}

export function StrategyWorkbench({
  profiles,
  form,
  onFormChange,
  prompt,
  onPromptChange,
  onCompile,
  compiling,
  compileNotes,
  preflight,
  onRun,
  busy,
}: StrategyWorkbenchProps) {
  const datasets = profiles?.datasets ?? FALLBACK_DATASETS;
  const markets = profiles?.markets.map((item) => item.id) ?? FALLBACK_MARKETS;
  const brokers = profiles?.brokers.map((item) => item.id) ?? FALLBACK_BROKERS;
  const taxes = profiles?.taxes.map((item) => item.id) ?? FALLBACK_TAXES;
  return (
    <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
      <header className="mb-4 flex items-center justify-between gap-4">
        <h2 className="text-sm font-semibold uppercase tracking-widest text-slate-400">
          Strategy Workbench
        </h2>
        <span className="text-xs text-slate-500">NL → config · SubQ Savant</span>
      </header>
      <div className="flex flex-col gap-2 sm:flex-row">
        <input
          value={prompt}
          onChange={(event) => onPromptChange(event.target.value)}
          placeholder="Describe a strategy, e.g. 5x MIS on HDFC Bank, 2% daily loss cap, 10/30 SL-TP"
          className={`${CONTROL_CLASS} flex-1`}
        />
        <button
          type="button"
          onClick={onCompile}
          disabled={compiling || prompt.trim() === ""}
          className="inline-flex items-center justify-center gap-2 rounded-lg border border-violet-500/40 bg-violet-500/10 px-3 py-1.5 text-sm font-medium text-violet-200 transition hover:bg-violet-500/20 disabled:cursor-not-allowed disabled:opacity-50"
        >
          {compiling ? (
            <Loader2 className="h-4 w-4 animate-spin" aria-hidden />
          ) : (
            <Sparkles className="h-4 w-4" aria-hidden />
          )}
          Compile
        </button>
      </div>
      {compileNotes.length > 0 && (
        <div className="mt-3 rounded-xl border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-200">
          <p className="mb-1 font-semibold">Savant schedule auto-repaired:</p>
          <ul className="list-disc space-y-0.5 pl-4">
            {compileNotes.map((note) => (
              <li key={note}>{note}</li>
            ))}
          </ul>
        </div>
      )}
      <div className="mt-4 grid grid-cols-2 gap-3 md:grid-cols-3">
        <SelectField
          label="Market"
          value={form.marketId}
          options={markets}
          onChange={(value) => onFormChange({ marketId: value })}
        />
        <SelectField
          label="Broker"
          value={form.brokerId}
          options={brokers}
          onChange={(value) => onFormChange({ brokerId: value })}
        />
        <SelectField
          label="Tax regime"
          value={form.taxId}
          options={taxes}
          onChange={(value) => onFormChange({ taxId: value })}
        />
        <SelectField
          label="Dataset"
          value={form.dataset}
          options={datasets}
          onChange={(value) => onFormChange({ dataset: value })}
        />
        <NumberField
          label="Capital"
          value={form.totalCapital}
          step={1000}
          onChange={(value) => onFormChange({ totalCapital: value })}
        />
        <NumberField
          label="Active capital %"
          value={form.activeCapitalPct}
          step={0.05}
          onChange={(value) => onFormChange({ activeCapitalPct: value })}
        />
        <NumberField
          label="Daily max loss %"
          value={form.dailyMaxLossPct}
          step={0.005}
          onChange={(value) => onFormChange({ dailyMaxLossPct: value })}
        />
        <NumberField
          label="SL points"
          value={form.slPoints}
          step={1}
          onChange={(value) => onFormChange({ slPoints: value })}
        />
        <NumberField
          label="TP points"
          value={form.tpPoints}
          step={1}
          onChange={(value) => onFormChange({ tpPoints: value })}
        />
      </div>
      <div className="mt-3">
        <Field label="yfinance symbol (optional, disk-cached)">
          <input
            value={form.yfinanceSymbol}
            onChange={(event) => onFormChange({ yfinanceSymbol: event.target.value })}
            placeholder="e.g. AAPL - leave empty to use the bundled dataset"
            className={CONTROL_CLASS}
          />
        </Field>
      </div>
      <PreflightBanner preflight={preflight} />
      <button
        type="button"
        onClick={onRun}
        disabled={busy}
        className="mt-4 inline-flex w-full items-center justify-center gap-2 rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-3 py-2 text-sm font-semibold text-emerald-200 transition hover:bg-emerald-500/20 disabled:cursor-not-allowed disabled:opacity-50"
      >
        {busy ? (
          <Loader2 className="h-4 w-4 animate-spin" aria-hidden />
        ) : (
          <Play className="h-4 w-4" aria-hidden />
        )}
        Run Pre-flight + Backtest
      </button>
    </section>
  );
}
