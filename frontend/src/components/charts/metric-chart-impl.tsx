"use client";

import { useState } from "react";
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { cn } from "@/lib/utils";

export type ChartSeries = { key: string; label: string; color: string };

// A reusable time-series chart.
// - Hover to see exact values.
// - Click a legend item to hide/show that line.
export function MetricChart<T extends { time: string }>({
  data,
  series: allSeries,
  unit = "",
  yMax,
  height = 220,
}: {
  data: T[];
  series: ChartSeries[];
  unit?: string;
  yMax?: number;
  height?: number;
}) {
  const [hidden, setHidden] = useState<string[]>([]);
  const toggle = (key: string) =>
    setHidden((h) => (h.includes(key) ? h.filter((k) => k !== key) : [...h, key]));
  const tickEvery = Math.max(0, Math.ceil(data.length / 5) - 1);
  // Skip lines the data doesn't have (e.g. "Peak" when the API only gives averages).
  const series = allSeries.filter((s) => data.some((d) => (d as Record<string, unknown>)[s.key] != null));

  if (data.length === 0) {
    return (
      <div className="text-muted-foreground grid place-items-center rounded-md border border-dashed text-sm" style={{ height }}>
        No data for this period yet.
      </div>
    );
  }

  return (
    <div>
      {series.length > 1 && (
        <div className="mb-3 flex flex-wrap gap-2">
          {series.map((s) => {
            const off = hidden.includes(s.key);
            return (
              <button
                key={s.key}
                type="button"
                onClick={() => toggle(s.key)}
                aria-pressed={!off}
                className={cn(
                  "hover:bg-secondary flex items-center gap-1.5 rounded-md border px-2 py-1 text-xs transition-opacity",
                  off && "opacity-45",
                )}
              >
                <span className="size-2 rounded-full" style={{ background: s.color }} />
                {s.label}
              </button>
            );
          })}
        </div>
      )}
      <div style={{ height }} className="w-full">
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart data={data} margin={{ top: 8, right: 4, left: 0, bottom: 0 }}>
            <defs>
              {series.map((s) => (
                <linearGradient key={s.key} id={`fill-${s.key}`} x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor={s.color} stopOpacity={0.25} />
                  <stop offset="100%" stopColor={s.color} stopOpacity={0} />
                </linearGradient>
              ))}
            </defs>
            <CartesianGrid stroke="var(--border)" strokeDasharray="3 3" vertical={false} />
            <XAxis
              dataKey="time"
              tick={{ fill: "var(--muted-foreground)", fontSize: 11 }}
              tickLine={false}
              axisLine={false}
              interval={tickEvery}
              minTickGap={8}
            />
            <YAxis
              tick={{ fill: "var(--muted-foreground)", fontSize: 11 }}
              tickLine={false}
              axisLine={false}
              domain={[0, yMax ?? "auto"]}
              tickFormatter={(v) => (unit === "%" ? `${v}%` : String(v))}
              width={48}
            />
            <Tooltip
              cursor={{ stroke: "#3a4358" }}
              contentStyle={{
                background: "var(--popover)",
                border: "1px solid var(--border)",
                borderRadius: 8,
                fontSize: 12,
              }}
              labelStyle={{ color: "var(--muted-foreground)", marginBottom: 4 }}
              formatter={(value, name) => {
                const s = series.find((x) => x.key === name);
                return [`${value}${unit}`, s?.label ?? name];
              }}
            />
            {series.map((s) => (
              <Area
                key={s.key}
                hide={hidden.includes(s.key)}
                type="monotone"
                dataKey={s.key}
                stroke={s.color}
                strokeWidth={2}
                fill={`url(#fill-${s.key})`}
                dot={false}
                activeDot={{ r: 4, strokeWidth: 0 }}
                isAnimationActive={false}
              />
            ))}
          </AreaChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
