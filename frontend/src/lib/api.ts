export const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export interface ProfileSummary {
  id: string;
  name: string;
  effective_from: string;
}

export interface ProfilesResponse {
  markets: ProfileSummary[];
  brokers: ProfileSummary[];
  taxes: ProfileSummary[];
  datasets: string[];
  pdfs: string[];
}

export interface StrategySpec {
  total_capital: number;
  active_capital_pct: number;
  leverage: number | null;
  daily_max_loss_pct: number;
  sl_points: number;
  tp_points: number;
  slippage_pct: number;
}

export interface BacktestRequest {
  dataset: string;
  yfinance_symbol: string | null;
  yfinance_interval: string;
  start_date: string | null;
  end_date: string | null;
  market_id: string | null;
  broker_id: string | null;
  tax_id: string | null;
  strategy: StrategySpec;
}

export type ExitReason = "SL" | "TP" | "EOD";

export interface TradeRecord {
  date: string;
  entry_price: number;
  exit_price: number;
  exit_reason: ExitReason;
  qty: number;
  gross_pnl: number;
  charges: number;
  net_pnl: number;
  is_ambiguous_bar: boolean;
  ambiguous_worst_pnl: number;
  ambiguous_best_pnl: number;
}

export interface RejectionRecord {
  date: string;
  timestamp: string;
  reason_code: string;
  detail: string;
  required_margin: number;
  available_buying_power: number;
}

export interface ProfitWaterfall {
  gross_pnl: number;
  brokerage: number;
  statutory_charges: number;
  slippage_cost: number;
  pre_tax_net: number;
  estimated_tax: number;
  profit_in_bank: number;
  roi_on_total_pct: number;
  max_drawdown_pct: number;
  backup_vault_untouched: boolean;
}

export interface PreflightResult {
  valid: boolean;
  errors: string[];
  warnings: string[];
}

export interface BacktestResult {
  dataset: string;
  trades: TradeRecord[];
  rejections: RejectionRecord[];
  ambiguous_bars: number;
  waterfall: ProfitWaterfall;
  final_active_balance: number;
  backup_balance: number;
}

export interface TokenBreakdown {
  prompt_tokens: number;
  ohlcv_tokens: number;
  broker_pdf_tokens: number;
  tax_pdf_tokens: number;
  catalyst_pdf_tokens: number;
  audit_log_tokens: number;
  total_tokens: number;
  context_limit: number;
  compacted: boolean;
}

export interface CompileResponse {
  request: BacktestRequest;
  preflight: PreflightResult;
  repair_notes: string[];
  token_breakdown: TokenBreakdown;
}

export interface CausalFinding {
  trade_date: string;
  outcome: string;
  linked_document: string;
  evidence_quote: string;
  explanation: string;
}

export interface ABComparison {
  original_result: BacktestResult;
  proposed_result: BacktestResult;
  profit_in_bank_delta: number;
  rejection_count_delta: number;
  max_drawdown_delta: number;
}

export type ReasoningEffort = "low" | "high" | "max";

export interface ForensicsRequest {
  backtest_request: BacktestRequest;
  pdf_paths: string[];
  extra_ohlcv_datasets: string[];
  max_input_tokens: number;
  reasoning_effort: ReasoningEffort;
}

export interface ForensicsResponse {
  token_breakdown: TokenBreakdown;
  summary: string;
  findings: CausalFinding[];
  proposed_request: BacktestRequest;
  repair_notes: string[];
  ab_comparison: ABComparison;
}

export class ApiError extends Error {
  readonly status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

function describeDetail(detail: unknown): string | null {
  if (typeof detail === "string") {
    return detail;
  }
  if (Array.isArray(detail)) {
    return detail
      .map((item) => {
        if (typeof item === "string") {
          return item;
        }
        if (typeof item === "object" && item !== null && "msg" in item) {
          const message = (item as { msg: unknown }).msg;
          if (typeof message === "string") {
            return message;
          }
        }
        return JSON.stringify(item);
      })
      .join("; ");
  }
  if (detail === undefined || detail === null) {
    return null;
  }
  return JSON.stringify(detail);
}

async function parseError(response: Response): Promise<string> {
  try {
    const body: unknown = await response.json();
    if (typeof body === "object" && body !== null && "detail" in body) {
      const described = describeDetail((body as { detail: unknown }).detail);
      if (described !== null) {
        return described;
      }
    }
  } catch {
    // fall through to the generic message
  }
  return `Request failed with status ${response.status}`;
}

async function request(path: string, init?: RequestInit): Promise<unknown> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      cache: "no-store",
      ...init,
      headers: {
        "Content-Type": "application/json",
        ...(init?.headers ?? {}),
      },
    });
  } catch {
    throw new ApiError(
      `Cannot reach the Opentrade API at ${API_BASE_URL}. Is the backend running?`,
      0,
    );
  }
  if (!response.ok) {
    throw new ApiError(await parseError(response), response.status);
  }
  const payload: unknown = await response.json();
  return payload;
}

function asRecord(value: unknown): Record<string, unknown> {
  return typeof value === "object" && value !== null ? (value as Record<string, unknown>) : {};
}

function num(value: unknown, fallback = 0): number {
  if (typeof value === "number") {
    return Number.isFinite(value) ? value : fallback;
  }
  if (typeof value === "string" && value.trim() !== "") {
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : fallback;
  }
  return fallback;
}

function str(value: unknown, fallback = ""): string {
  return typeof value === "string" ? value : fallback;
}

function optionalString(value: unknown): string | null {
  return typeof value === "string" && value !== "" ? value : null;
}

function bool(value: unknown, fallback = false): boolean {
  return typeof value === "boolean" ? value : fallback;
}

function stringList(value: unknown): string[] {
  return Array.isArray(value)
    ? value.filter((item): item is string => typeof item === "string")
    : [];
}

function arrayOf<T>(value: unknown, normalize: (item: unknown) => T): T[] {
  return Array.isArray(value) ? value.map(normalize) : [];
}

function exitReason(value: unknown): ExitReason {
  return value === "SL" || value === "TP" || value === "EOD" ? value : "EOD";
}

function normalizeProfileSummary(raw: unknown): ProfileSummary {
  const item = asRecord(raw);
  return {
    id: str(item.id),
    name: str(item.name),
    effective_from: str(item.effective_from),
  };
}

function normalizeProfilesResponse(raw: unknown): ProfilesResponse {
  const item = asRecord(raw);
  return {
    markets: arrayOf(item.markets, normalizeProfileSummary),
    brokers: arrayOf(item.brokers, normalizeProfileSummary),
    taxes: arrayOf(item.taxes, normalizeProfileSummary),
    datasets: stringList(item.datasets),
    pdfs: stringList(item.pdfs),
  };
}

function normalizePreflightResult(raw: unknown): PreflightResult {
  const item = asRecord(raw);
  return {
    valid: bool(item.valid),
    errors: stringList(item.errors),
    warnings: stringList(item.warnings),
  };
}

function normalizeTokenBreakdown(raw: unknown): TokenBreakdown {
  const item = asRecord(raw);
  return {
    prompt_tokens: Math.trunc(num(item.prompt_tokens)),
    ohlcv_tokens: Math.trunc(num(item.ohlcv_tokens)),
    broker_pdf_tokens: Math.trunc(num(item.broker_pdf_tokens)),
    tax_pdf_tokens: Math.trunc(num(item.tax_pdf_tokens)),
    catalyst_pdf_tokens: Math.trunc(num(item.catalyst_pdf_tokens)),
    audit_log_tokens: Math.trunc(num(item.audit_log_tokens)),
    total_tokens: Math.trunc(num(item.total_tokens)),
    context_limit: Math.trunc(num(item.context_limit, 4_194_304)),
    compacted: bool(item.compacted),
  };
}

function normalizeStrategySpec(raw: unknown): StrategySpec {
  const item = asRecord(raw);
  return {
    total_capital: num(item.total_capital),
    active_capital_pct: num(item.active_capital_pct, 0.5),
    leverage:
      item.leverage === null || item.leverage === undefined ? null : num(item.leverage),
    daily_max_loss_pct: num(item.daily_max_loss_pct, 0.02),
    sl_points: num(item.sl_points, 10),
    tp_points: num(item.tp_points, 30),
    slippage_pct: num(item.slippage_pct),
  };
}

function normalizeBacktestRequest(raw: unknown): BacktestRequest {
  const item = asRecord(raw);
  return {
    dataset: str(item.dataset),
    yfinance_symbol: optionalString(item.yfinance_symbol),
    yfinance_interval: str(item.yfinance_interval, "1d"),
    start_date: optionalString(item.start_date),
    end_date: optionalString(item.end_date),
    market_id: optionalString(item.market_id),
    broker_id: optionalString(item.broker_id),
    tax_id: optionalString(item.tax_id),
    strategy: normalizeStrategySpec(item.strategy),
  };
}

function normalizeTradeRecord(raw: unknown): TradeRecord {
  const item = asRecord(raw);
  return {
    date: str(item.date),
    entry_price: num(item.entry_price),
    exit_price: num(item.exit_price),
    exit_reason: exitReason(item.exit_reason),
    qty: Math.trunc(num(item.qty)),
    gross_pnl: num(item.gross_pnl),
    charges: num(item.charges),
    net_pnl: num(item.net_pnl),
    is_ambiguous_bar: bool(item.is_ambiguous_bar),
    ambiguous_worst_pnl: num(item.ambiguous_worst_pnl),
    ambiguous_best_pnl: num(item.ambiguous_best_pnl),
  };
}

function normalizeRejectionRecord(raw: unknown): RejectionRecord {
  const item = asRecord(raw);
  return {
    date: str(item.date),
    timestamp: str(item.timestamp),
    reason_code: str(item.reason_code, "UNKNOWN"),
    detail: str(item.detail),
    required_margin: num(item.required_margin),
    available_buying_power: num(item.available_buying_power),
  };
}

function normalizeProfitWaterfall(raw: unknown): ProfitWaterfall {
  const item = asRecord(raw);
  return {
    gross_pnl: num(item.gross_pnl),
    brokerage: num(item.brokerage),
    statutory_charges: num(item.statutory_charges),
    slippage_cost: num(item.slippage_cost),
    pre_tax_net: num(item.pre_tax_net),
    estimated_tax: num(item.estimated_tax),
    profit_in_bank: num(item.profit_in_bank),
    roi_on_total_pct: num(item.roi_on_total_pct),
    max_drawdown_pct: num(item.max_drawdown_pct),
    backup_vault_untouched: bool(item.backup_vault_untouched),
  };
}

function normalizeBacktestResult(raw: unknown): BacktestResult {
  const item = asRecord(raw);
  return {
    dataset: str(item.dataset),
    trades: arrayOf(item.trades, normalizeTradeRecord),
    rejections: arrayOf(item.rejections, normalizeRejectionRecord),
    ambiguous_bars: Math.trunc(num(item.ambiguous_bars)),
    waterfall: normalizeProfitWaterfall(item.waterfall),
    final_active_balance: num(item.final_active_balance),
    backup_balance: num(item.backup_balance),
  };
}

function normalizeCausalFinding(raw: unknown): CausalFinding {
  const item = asRecord(raw);
  return {
    trade_date: str(item.trade_date),
    outcome: str(item.outcome),
    linked_document: str(item.linked_document),
    evidence_quote: str(item.evidence_quote),
    explanation: str(item.explanation),
  };
}

function normalizeABComparison(raw: unknown): ABComparison {
  const item = asRecord(raw);
  return {
    original_result: normalizeBacktestResult(item.original_result),
    proposed_result: normalizeBacktestResult(item.proposed_result),
    profit_in_bank_delta: num(item.profit_in_bank_delta),
    rejection_count_delta: Math.trunc(num(item.rejection_count_delta)),
    max_drawdown_delta: num(item.max_drawdown_delta),
  };
}

function normalizeCompileResponse(raw: unknown): CompileResponse {
  const item = asRecord(raw);
  return {
    request: normalizeBacktestRequest(item.request),
    preflight: normalizePreflightResult(item.preflight),
    repair_notes: stringList(item.repair_notes),
    token_breakdown: normalizeTokenBreakdown(item.token_breakdown),
  };
}

function normalizeForensicsResponse(raw: unknown): ForensicsResponse {
  const item = asRecord(raw);
  return {
    token_breakdown: normalizeTokenBreakdown(item.token_breakdown),
    summary: str(item.summary),
    findings: arrayOf(item.findings, normalizeCausalFinding),
    proposed_request: normalizeBacktestRequest(item.proposed_request),
    repair_notes: stringList(item.repair_notes),
    ab_comparison: normalizeABComparison(item.ab_comparison),
  };
}

export async function fetchProfiles(): Promise<ProfilesResponse> {
  return normalizeProfilesResponse(await request("/api/profiles"));
}

export async function runPreflight(
  backtestRequest: BacktestRequest,
): Promise<PreflightResult> {
  return normalizePreflightResult(
    await request("/api/preflight", {
      method: "POST",
      body: JSON.stringify(backtestRequest),
    }),
  );
}

export async function runBacktest(backtestRequest: BacktestRequest): Promise<BacktestResult> {
  return normalizeBacktestResult(
    await request("/api/backtest", {
      method: "POST",
      body: JSON.stringify(backtestRequest),
    }),
  );
}

export async function compileStrategy(
  prompt: string,
  pdfPaths: string[],
): Promise<CompileResponse> {
  return normalizeCompileResponse(
    await request("/api/savant/compile", {
      method: "POST",
      body: JSON.stringify({ prompt, pdf_paths: pdfPaths }),
    }),
  );
}

export async function previewForensicsTokens(
  forensicsRequest: ForensicsRequest,
): Promise<TokenBreakdown> {
  return normalizeTokenBreakdown(
    await request("/api/savant/forensics/preview-tokens", {
      method: "POST",
      body: JSON.stringify(forensicsRequest),
    }),
  );
}

export async function runForensics(
  forensicsRequest: ForensicsRequest,
): Promise<ForensicsResponse> {
  return normalizeForensicsResponse(
    await request("/api/savant/forensics", {
      method: "POST",
      body: JSON.stringify(forensicsRequest),
    }),
  );
}
