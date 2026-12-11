export type NumericInput = number | string | null | undefined;

const EMPTY = "—";

const LOCALES: Record<string, string> = {
  INR: "en-IN",
  USD: "en-US",
  CNY: "zh-CN",
};

const SYMBOLS: Record<string, string> = {
  INR: "₹",
  USD: "$",
  CNY: "¥",
};

function toFiniteNumber(value: NumericInput): number | null {
  if (value === null || value === undefined) {
    return null;
  }
  if (typeof value === "string" && value.trim() === "") {
    return null;
  }
  const parsed = typeof value === "number" ? value : Number(value);
  return Number.isFinite(parsed) ? parsed : null;
}

export function formatMoney(value: NumericInput, currency = "INR"): string {
  const parsed = toFiniteNumber(value);
  if (parsed === null) {
    return EMPTY;
  }
  const locale = LOCALES[currency] ?? "en-US";
  const symbol = SYMBOLS[currency] ?? `${currency} `;
  const sign = parsed < 0 ? "-" : "";
  const formatted = new Intl.NumberFormat(locale, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(Math.abs(parsed));
  return `${sign}${symbol}${formatted}`;
}

export function formatSignedMoney(value: NumericInput, currency = "INR"): string {
  const parsed = toFiniteNumber(value);
  if (parsed === null) {
    return EMPTY;
  }
  const sign = parsed > 0 ? "+" : "";
  return `${sign}${formatMoney(parsed, currency)}`;
}

export function formatPct(value: NumericInput): string {
  const parsed = toFiniteNumber(value);
  if (parsed === null) {
    return EMPTY;
  }
  return `${parsed.toFixed(2)}%`;
}

export function formatCompact(value: NumericInput): string {
  const parsed = toFiniteNumber(value);
  if (parsed === null) {
    return EMPTY;
  }
  return new Intl.NumberFormat("en-US", {
    notation: "compact",
    maximumFractionDigits: 2,
  }).format(parsed);
}

export function formatCount(value: NumericInput): string {
  const parsed = toFiniteNumber(value);
  if (parsed === null) {
    return EMPTY;
  }
  return new Intl.NumberFormat("en-US").format(parsed);
}
