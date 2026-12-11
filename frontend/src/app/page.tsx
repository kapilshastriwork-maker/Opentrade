"use client";

import { useEffect, useState } from "react";
import { AlertTriangle, Wifi, WifiOff } from "lucide-react";

import { AuditLogs } from "@/components/AuditLogs";
import { EquityChart } from "@/components/EquityChart";
import { ForensicsPanel } from "@/components/ForensicsPanel";
import { StrategyWorkbench } from "@/components/StrategyWorkbench";
import { WaterfallCard } from "@/components/WaterfallCard";
import {
  ApiError,
  compileStrategy,
  fetchProfiles,
  previewForensicsTokens,
  runBacktest,
  runForensics,
  runPreflight,
  type BacktestResult,
  type ForensicsResponse,
  type PreflightResult,
  type ProfilesResponse,
  type ReasoningEffort,
  type TokenBreakdown,
} from "@/lib/api";
import {
  DEFAULT_FORM,
  PRESETS,
  currencyForMarket,
  toBacktestRequest,
  type Preset,
  type TerminalForm,
} from "@/lib/presets";

const MAX_INPUT_TOKENS = 3_800_000;

const FALLBACK_PDFS = [
  "sample_broker_circular.pdf",
  "sample_india_tax_rules.pdf",
  "sample_macro_earnings_brief.pdf",
];

function errorMessage(error: unknown): string {
  return error instanceof ApiError ? error.message : "Unexpected error. Check the backend logs.";
}

export default function Home() {
  const [profiles, setProfiles] = useState<ProfilesResponse | null>(null);
  const [form, setForm] = useState<TerminalForm>(DEFAULT_FORM);
  const [prompt, setPrompt] = useState(
    "Trade HDFC Bank intraday with a 10 point stop and 30 point target, risking 2% of 20k at 5x MIS",
  );
  const [preflight, setPreflight] = useState<PreflightResult | null>(null);
  const [result, setResult] = useState<BacktestResult | null>(null);
  const [tokens, setTokens] = useState<TokenBreakdown | null>(null);
  const [forensics, setForensics] = useState<ForensicsResponse | null>(null);
  const [selectedPdfs, setSelectedPdfs] = useState<string[]>([]);
  const [reasoningEffort, setReasoningEffort] = useState<ReasoningEffort>("high");
  const [busy, setBusy] = useState(false);
  const [compiling, setCompiling] = useState(false);
  const [runningForensics, setRunningForensics] = useState(false);
  const [elapsedSeconds, setElapsedSeconds] = useState(0);
  const [compileNotes, setCompileNotes] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const currency = currencyForMarket(form.marketId);
  const pdfs = profiles?.pdfs ?? FALLBACK_PDFS;

  useEffect(() => {
    let cancelled = false;
    fetchProfiles()
      .then((response) => {
        if (!cancelled) {
          setProfiles(response);
        }
      })
      .catch((caught: unknown) => {
        if (!cancelled) {
          setError(errorMessage(caught));
        }
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (!runningForensics) {
      return;
    }
    const timer = window.setInterval(() => {
      setElapsedSeconds((value) => value + 1);
    }, 1000);
    return () => window.clearInterval(timer);
  }, [runningForensics]);

  function updateForm(patch: Partial<TerminalForm>): void {
    setForm((current) => ({ ...current, ...patch }));
  }

  function togglePdf(name: string): void {
    setSelectedPdfs((current) =>
      current.includes(name) ? current.filter((item) => item !== name) : [...current, name],
    );
  }

  async function runRequest(
    nextForm: TerminalForm,
    allowYfinanceFallback: boolean,
  ): Promise<void> {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const request = toBacktestRequest(nextForm);
      const preflightResult = await runPreflight(request);
      setPreflight(preflightResult);
      if (!preflightResult.valid) {
        setResult(null);
        setTokens(null);
        return;
      }
      const [backtestResult, tokenBreakdown] = await Promise.all([
        runBacktest(request),
        previewForensicsTokens({
          backtest_request: request,
          pdf_paths: [],
          extra_ohlcv_datasets: [],
          max_input_tokens: MAX_INPUT_TOKENS,
          reasoning_effort: reasoningEffort,
        }),
      ]);
      setResult(backtestResult);
      setTokens(tokenBreakdown);
    } catch (caught) {
      if (allowYfinanceFallback && nextForm.yfinanceSymbol.trim() !== "") {
        const fallbackForm: TerminalForm = { ...nextForm, yfinanceSymbol: "" };
        setForm(fallbackForm);
        setNotice(
          `yfinance unavailable for ${nextForm.yfinanceSymbol.trim()} - fell back to bundled ${fallbackForm.dataset}.`,
        );
        await runRequest(fallbackForm, false);
      } else {
        setError(errorMessage(caught));
      }
    } finally {
      setBusy(false);
    }
  }

  function applyPreset(preset: Preset): void {
    setForm(preset.form);
    setReasoningEffort(preset.reasoningEffort);
    setForensics(null);
    setCompileNotes([]);
    void runRequest(preset.form, preset.id === "us-multi");
  }

  async function handleCompile(): Promise<void> {
    setCompiling(true);
    setError(null);
    try {
      const compiled = await compileStrategy(prompt, selectedPdfs);
      const nextForm: TerminalForm = {
        ...form,
        dataset: compiled.request.dataset,
        yfinanceSymbol: compiled.request.yfinance_symbol ?? "",
        marketId: compiled.request.market_id ?? form.marketId,
        brokerId: compiled.request.broker_id ?? form.brokerId,
        taxId: compiled.request.tax_id ?? form.taxId,
        totalCapital: compiled.request.strategy.total_capital,
        activeCapitalPct: compiled.request.strategy.active_capital_pct,
        dailyMaxLossPct: compiled.request.strategy.daily_max_loss_pct,
        slPoints: compiled.request.strategy.sl_points,
        tpPoints: compiled.request.strategy.tp_points,
      };
      setForm(nextForm);
      setCompileNotes(compiled.repair_notes);
      setPreflight(compiled.preflight);
      await runRequest(nextForm, false);
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setCompiling(false);
    }
  }

  async function handleForensics(): Promise<void> {
    setRunningForensics(true);
    setElapsedSeconds(0);
    setError(null);
    try {
      const response = await runForensics({
        backtest_request: toBacktestRequest(form),
        pdf_paths: selectedPdfs,
        extra_ohlcv_datasets: [],
        max_input_tokens: MAX_INPUT_TOKENS,
        reasoning_effort: reasoningEffort,
      });
      setForensics(response);
      setTokens(response.token_breakdown);
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setRunningForensics(false);
    }
  }

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      <header className="border-b border-slate-800 bg-slate-950/80">
        <div className="mx-auto flex max-w-7xl flex-col gap-4 px-6 py-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <p className="text-[10px] font-semibold uppercase tracking-[0.35em] text-emerald-400">
                Opentrade
              </p>
              <h1 className="text-xl font-semibold">Quant Terminal</h1>
            </div>
            {profiles !== null ? (
              <span className="flex items-center gap-1.5 text-xs text-emerald-300">
                <Wifi className="h-3.5 w-3.5" aria-hidden /> API online
              </span>
            ) : (
              <span className="flex items-center gap-1.5 text-xs text-slate-500">
                <WifiOff className="h-3.5 w-3.5" aria-hidden /> API offline
              </span>
            )}
          </div>
          <div className="flex flex-wrap gap-2">
            {PRESETS.map((preset) => (
              <button
                key={preset.id}
                type="button"
                title={preset.description}
                onClick={() => applyPreset(preset)}
                className="rounded-full border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:border-emerald-500/50 hover:text-emerald-200"
              >
                {preset.label}
              </button>
            ))}
          </div>
        </div>
      </header>

      {(error !== null || notice !== null) && (
        <div className="mx-auto max-w-7xl space-y-2 px-6 pt-4">
          {error !== null && (
            <div className="flex items-start gap-2 rounded-xl border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
              <span className="flex-1">{error}</span>
              <button
                type="button"
                onClick={() => setError(null)}
                className="text-rose-300 hover:text-rose-100"
              >
                dismiss
              </button>
            </div>
          )}
          {notice !== null && (
            <div className="rounded-xl border border-sky-500/30 bg-sky-500/10 px-3 py-2 text-xs text-sky-200">
              {notice}
            </div>
          )}
        </div>
      )}

      <main className="mx-auto grid max-w-7xl gap-6 px-6 py-6 lg:grid-cols-2">
        <div className="space-y-6">
          <StrategyWorkbench
            profiles={profiles}
            form={form}
            onFormChange={updateForm}
            prompt={prompt}
            onPromptChange={setPrompt}
            onCompile={() => {
              void handleCompile();
            }}
            compiling={compiling}
            compileNotes={compileNotes}
            preflight={preflight}
            onRun={() => {
              void runRequest(form, false);
            }}
            busy={busy}
          />
          <WaterfallCard
            waterfall={result?.waterfall ?? null}
            currency={currency}
            backupBalance={result?.backup_balance ?? 0}
          />
        </div>
        <div className="space-y-6">
          <EquityChart trades={result?.trades ?? []} currency={currency} />
          <ForensicsPanel
            pdfs={pdfs}
            selectedPdfs={selectedPdfs}
            onTogglePdf={togglePdf}
            reasoningEffort={reasoningEffort}
            onReasoningChange={setReasoningEffort}
            tokenBreakdown={tokens}
            forensics={forensics}
            onRun={() => {
              void handleForensics();
            }}
            running={runningForensics}
            elapsedSeconds={elapsedSeconds}
            currency={currency}
          />
        </div>
        <div className="lg:col-span-2">
          <AuditLogs result={result} currency={currency} />
        </div>
      </main>
    </div>
  );
}
