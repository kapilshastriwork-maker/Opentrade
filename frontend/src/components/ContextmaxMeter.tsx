import type { TokenBreakdown } from "@/lib/api";
import { formatCount } from "@/lib/format";

interface ContextmaxMeterProps {
  breakdown: TokenBreakdown | null;
}

type NumericTokenKey =
  | "ohlcv_tokens"
  | "broker_pdf_tokens"
  | "tax_pdf_tokens"
  | "catalyst_pdf_tokens"
  | "audit_log_tokens"
  | "prompt_tokens";

interface Segment {
  key: NumericTokenKey;
  label: string;
  className: string;
}

const SEGMENTS: ReadonlyArray<Segment> = [
  { key: "ohlcv_tokens", label: "OHLCV", className: "bg-sky-500" },
  { key: "broker_pdf_tokens", label: "Broker PDFs", className: "bg-violet-500" },
  { key: "tax_pdf_tokens", label: "Tax PDFs", className: "bg-fuchsia-500" },
  { key: "catalyst_pdf_tokens", label: "Catalyst PDFs", className: "bg-amber-500" },
  { key: "audit_log_tokens", label: "Audit Logs", className: "bg-emerald-500" },
  { key: "prompt_tokens", label: "Prompt", className: "bg-slate-500" },
];

export function ContextmaxMeter({ breakdown }: ContextmaxMeterProps) {
  const limit = breakdown?.context_limit ?? 4_194_304;
  const total = breakdown?.total_tokens ?? 0;
  const utilization = limit > 0 ? (total / limit) * 100 : 0;
  return (
    <div className="rounded-xl border border-slate-800 bg-slate-950/50 p-3">
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
        <p className="text-xs font-semibold uppercase tracking-widest text-slate-400">
          Contextmax Meter
        </p>
        <div className="flex items-center gap-2 text-[10px] text-slate-500">
          <span className="font-mono">
            {formatCount(total)} / {formatCount(limit)} tokens ({utilization.toFixed(3)}%)
          </span>
          {breakdown?.compacted === true && (
            <span className="rounded-full border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 font-semibold uppercase text-amber-300">
              Compacted
            </span>
          )}
        </div>
      </div>
      <div className="flex h-3 w-full overflow-hidden rounded-full bg-slate-800">
        {SEGMENTS.map((segment) => {
          const value = breakdown?.[segment.key] ?? 0;
          const width = total > 0 ? (value / total) * 100 : 0;
          return (
            <div
              key={segment.key}
              className={segment.className}
              style={{ width: `${width}%` }}
              title={`${segment.label}: ${formatCount(value)} tokens`}
            />
          );
        })}
      </div>
      <ul className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-[10px] text-slate-400">
        {SEGMENTS.map((segment) => (
          <li key={segment.key} className="flex items-center gap-1.5">
            <span className={`inline-block h-2 w-2 rounded-full ${segment.className}`} />
            {segment.label}
            <span className="font-mono text-slate-500">
              {formatCount(breakdown?.[segment.key] ?? 0)}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}
