"use client";

import { useEffect, useRef } from "react";
import {
  ColorType,
  CrosshairMode,
  LineSeries,
  createChart,
  type IChartApi,
  type ISeriesApi,
  type LineData,
  type UTCTimestamp,
} from "lightweight-charts";

import type { TradeRecord } from "@/lib/api";
import { formatMoney } from "@/lib/format";

interface EquityChartProps {
  trades: TradeRecord[];
  currency: string;
}

function dateToTimestamp(day: string): UTCTimestamp {
  return Math.floor(new Date(`${day}T00:00:00Z`).getTime() / 1000) as UTCTimestamp;
}

function buildEquityCurve(trades: TradeRecord[]): LineData<UTCTimestamp>[] {
  const netByTimestamp = new Map<number, number>();
  for (const trade of trades) {
    const timestamp = dateToTimestamp(trade.date);
    netByTimestamp.set(timestamp, (netByTimestamp.get(timestamp) ?? 0) + trade.net_pnl);
  }
  let cumulative = 0;
  return [...netByTimestamp.entries()]
    .sort(([left], [right]) => left - right)
    .map(([timestamp, net]) => {
      cumulative += net;
      return { time: timestamp as UTCTimestamp, value: Number(cumulative.toFixed(2)) };
    });
}

export function EquityChart({ trades, currency }: EquityChartProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const seriesRef = useRef<ISeriesApi<"Line"> | null>(null);

  useEffect(() => {
    const container = containerRef.current;
    if (container === null) {
      return;
    }
    const chart = createChart(container, {
      height: 280,
      layout: {
        background: { type: ColorType.Solid, color: "#070b12" },
        textColor: "#94a3b8",
      },
      grid: {
        vertLines: { color: "#16202b" },
        horzLines: { color: "#16202b" },
      },
      crosshair: { mode: CrosshairMode.Normal },
      rightPriceScale: { borderColor: "#1f2b38" },
      timeScale: { borderColor: "#1f2b38", timeVisible: false },
    });
    const series = chart.addSeries(LineSeries, {
      color: "#34d399",
      lineWidth: 2,
      priceLineVisible: false,
    });
    series.applyOptions({
      priceFormat: {
        type: "custom",
        formatter: (price: number) => formatMoney(price, currency),
      },
    });
    chartRef.current = chart;
    seriesRef.current = series;
    const observer = new ResizeObserver((entries) => {
      const entry = entries[0];
      if (entry !== undefined) {
        chart.applyOptions({ width: entry.contentRect.width });
      }
    });
    observer.observe(container);
    return () => {
      observer.disconnect();
      chart.remove();
      chartRef.current = null;
      seriesRef.current = null;
    };
  }, [currency]);

  useEffect(() => {
    const series = seriesRef.current;
    if (series === null) {
      return;
    }
    series.setData(buildEquityCurve(trades));
    chartRef.current?.timeScale().fitContent();
  }, [trades]);

  return (
    <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
      <header className="mb-4 flex items-center justify-between gap-4">
        <h2 className="text-sm font-semibold uppercase tracking-widest text-slate-400">
          Equity Curve
        </h2>
        <span className="text-xs text-slate-500">Cumulative net P&amp;L per session</span>
      </header>
      <div className="relative">
        <div ref={containerRef} className="w-full overflow-hidden rounded-xl" />
        {trades.length === 0 && (
          <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center gap-1 rounded-xl border border-dashed border-slate-700 bg-slate-950/70 text-center">
            <p className="text-sm font-medium text-slate-300">No trades executed</p>
            <p className="max-w-xs text-xs text-slate-500">
              Every entry was rejected. Open the Rejection Audit Log to see the reason codes.
            </p>
          </div>
        )}
      </div>
    </section>
  );
}
