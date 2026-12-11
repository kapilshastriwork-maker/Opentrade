import type { BacktestRequest, ReasoningEffort } from "@/lib/api";

export interface TerminalForm {
  dataset: string;
  yfinanceSymbol: string;
  marketId: string;
  brokerId: string;
  taxId: string;
  totalCapital: number;
  activeCapitalPct: number;
  dailyMaxLossPct: number;
  slPoints: number;
  tpPoints: number;
}

export interface Preset {
  id: string;
  label: string;
  description: string;
  form: TerminalForm;
  reasoningEffort: ReasoningEffort;
}

export const DEFAULT_FORM: TerminalForm = {
  dataset: "hdfcbank_nov2026_daily.csv",
  yfinanceSymbol: "",
  marketId: "nse_equity",
  brokerId: "zerodha_india",
  taxId: "india_fy26",
  totalCapital: 20000,
  activeCapitalPct: 0.5,
  dailyMaxLossPct: 0.02,
  slPoints: 10,
  tpPoints: 30,
};

export const PRESETS: Preset[] = [
  {
    id: "hdfcbank",
    label: "HDFCBANK Nov 2026 (₹20k | 5x MIS)",
    description: "20 real NSE sessions, Zerodha MIS, Indian speculative tax.",
    form: {
      ...DEFAULT_FORM,
      dataset: "hdfcbank_nov2026_daily.csv",
      yfinanceSymbol: "",
      marketId: "nse_equity",
      brokerId: "zerodha_india",
      taxId: "india_fy26",
    },
    reasoningEffort: "high",
  },
  {
    id: "nifty-fo",
    label: "NIFTY 50 F&O (65-Lot Trap)",
    description: "₹20k cannot buy a 65-unit Nifty lot: explicit lot rejections, not silent zeros.",
    form: {
      ...DEFAULT_FORM,
      dataset: "nifty50_nov2026_daily.csv",
      yfinanceSymbol: "",
      marketId: "nse_fo",
      brokerId: "zerodha_india",
      taxId: "india_fy26",
    },
    reasoningEffort: "high",
  },
  {
    id: "us-multi",
    label: "US Multi-Broker (HDFCBANK/AAPL | IBKR + IRS)",
    description: "US Reg-T market, IBKR per-share fees, IRS short-term tax, cached yfinance.",
    form: {
      ...DEFAULT_FORM,
      dataset: "hdfcbank_nov2026_daily.csv",
      yfinanceSymbol: "AAPL",
      marketId: "us_equity",
      brokerId: "ibkr_us",
      taxId: "usa_irs",
    },
    reasoningEffort: "max",
  },
];

export function toBacktestRequest(form: TerminalForm): BacktestRequest {
  const symbol = form.yfinanceSymbol.trim();
  return {
    dataset: form.dataset,
    yfinance_symbol: symbol === "" ? null : symbol,
    yfinance_interval: "1d",
    start_date: null,
    end_date: null,
    market_id: form.marketId,
    broker_id: form.brokerId,
    tax_id: form.taxId,
    strategy: {
      total_capital: form.totalCapital,
      active_capital_pct: form.activeCapitalPct,
      leverage: null,
      daily_max_loss_pct: form.dailyMaxLossPct,
      sl_points: form.slPoints,
      tp_points: form.tpPoints,
      slippage_pct: 0,
    },
  };
}

export function currencyForMarket(marketId: string): string {
  if (marketId === "us_equity") {
    return "USD";
  }
  if (marketId === "china_sse") {
    return "CNY";
  }
  return "INR";
}
