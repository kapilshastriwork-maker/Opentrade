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

export function formatMoney(value: number, currency = "INR"): string {
  const locale = LOCALES[currency] ?? "en-US";
  const symbol = SYMBOLS[currency] ?? `${currency} `;
  const sign = value < 0 ? "-" : "";
  const formatted = new Intl.NumberFormat(locale, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(Math.abs(value));
  return `${sign}${symbol}${formatted}`;
}

export function formatSignedMoney(value: number, currency = "INR"): string {
  const sign = value > 0 ? "+" : "";
  return `${sign}${formatMoney(value, currency)}`;
}

export function formatPct(value: number): string {
  return `${value.toFixed(2)}%`;
}

export function formatCompact(value: number): string {
  return new Intl.NumberFormat("en-US", {
    notation: "compact",
    maximumFractionDigits: 2,
  }).format(value);
}

export function formatCount(value: number): string {
  return new Intl.NumberFormat("en-US").format(value);
}
