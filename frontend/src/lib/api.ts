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

async function request<T>(path: string, init?: RequestInit): Promise<T> {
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
  const payload: T = await response.json();
  return payload;
}

export function fetchProfiles(): Promise<ProfilesResponse> {
  return request<ProfilesResponse>("/api/profiles");
}

export function runPreflight(backtestRequest: BacktestRequest): Promise<PreflightResult> {
  return request<PreflightResult>("/api/preflight", {
    method: "POST",
    body: JSON.stringify(backtestRequest),
  });
}

export function runBacktest(backtestRequest: BacktestRequest): Promise<BacktestResult> {
  return request<BacktestResult>("/api/backtest", {
    method: "POST",
    body: JSON.stringify(backtestRequest),
  });
}

export function compileStrategy(prompt: string, pdfPaths: string[]): Promise<CompileResponse> {
  return request<CompileResponse>("/api/savant/compile", {
    method: "POST",
    body: JSON.stringify({ prompt, pdf_paths: pdfPaths }),
  });
}

export function previewForensicsTokens(
  forensicsRequest: ForensicsRequest,
): Promise<TokenBreakdown> {
  return request<TokenBreakdown>("/api/savant/forensics/preview-tokens", {
    method: "POST",
    body: JSON.stringify(forensicsRequest),
  });
}

export function runForensics(forensicsRequest: ForensicsRequest): Promise<ForensicsResponse> {
  return request<ForensicsResponse>("/api/savant/forensics", {
    method: "POST",
    body: JSON.stringify(forensicsRequest),
  });
}
