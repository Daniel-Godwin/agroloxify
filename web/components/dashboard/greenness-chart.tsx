"use client";

import { useEffect, useRef, useState } from "react";

import type { PossibleCutOut } from "@/lib/api-schemas";
import { formatDay, type GreennessPoint } from "@/lib/greenness";

const HEIGHT = 260;
const MARGIN = { top: 12, right: 20, bottom: 28, left: 36 };
const Y_TICKS = [0, 0.2, 0.4, 0.6, 0.8, 1];
const LINE = "#008a17";
const CUT = "#f59e0b";
const MONTH_LABEL_WIDTH = 44;

const monthLabel = new Intl.DateTimeFormat("en-GB", {
  month: "short",
  timeZone: "UTC",
});

// First of each month between two times, so date labels sit on real dates.
function monthStarts(from: number, to: number): number[] {
  const start = new Date(from);
  const ticks: number[] = [];
  for (let m = start.getUTCMonth() + 1; ; m++) {
    const t = Date.UTC(start.getUTCFullYear(), m, 1);
    if (t > to) return ticks;
    ticks.push(t);
  }
}

interface Props {
  points: GreennessPoint[];
  cuts: PossibleCutOut[];
  range: [from: number, to: number];
}

export function GreennessChart({ points, cuts, range: [first, last] }: Props) {
  const frame = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  const [active, setActive] = useState<number | null>(null);

  useEffect(() => {
    const element = frame.current;
    if (!element) return;
    const observer = new ResizeObserver(([entry]) =>
      setWidth(entry.contentRect.width),
    );
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  const plotRight = width - MARGIN.right;
  const plotBottom = HEIGHT - MARGIN.bottom;

  const x = (time: number) =>
    last === first
      ? (MARGIN.left + plotRight) / 2
      : MARGIN.left + ((time - first) / (last - first)) * (plotRight - MARGIN.left);
  // NDVI can dip below 0 over water; pin those to the baseline.
  const y = (value: number) =>
    plotBottom - Math.max(0, value) * (plotBottom - MARGIN.top);

  function selectNearest(clientX: number) {
    const left = frame.current?.getBoundingClientRect().left ?? 0;
    const target = clientX - left;
    let nearest = 0;
    points.forEach((p, i) => {
      if (Math.abs(x(p.time) - target) < Math.abs(x(points[nearest].time) - target)) {
        nearest = i;
      }
    });
    setActive(nearest);
  }

  function onKeyDown(event: React.KeyboardEvent) {
    const step = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
    if (!step) return;
    event.preventDefault();
    setActive((current) =>
      Math.min(points.length - 1, Math.max(0, (current ?? points.length) + step)),
    );
  }

  const point = active === null ? null : points[active];
  const months = monthStarts(first, last);
  const labelEvery = Math.ceil(
    (months.length * MONTH_LABEL_WIDTH) / Math.max(1, plotRight - MARGIN.left),
  );
  const path = points
    .map((p, i) => `${i ? "L" : "M"}${x(p.time)},${y(p.value)}`)
    .join("");

  return (
    <div
      ref={frame}
      className="relative rounded-sm outline-offset-4"
      style={{ height: HEIGHT }}
      tabIndex={0}
      role="group"
      aria-label="Greenness over time. Use the left and right arrow keys to read each date."
      onPointerMove={(e) => selectNearest(e.clientX)}
      onPointerDown={(e) => selectNearest(e.clientX)}
      onPointerLeave={() => setActive(null)}
      onFocus={() => setActive((current) => current ?? points.length - 1)}
      onBlur={() => setActive(null)}
      onKeyDown={onKeyDown}
    >
      {width > 0 && (
        <svg width={width} height={HEIGHT} aria-hidden="true">
          {Y_TICKS.map((tick) => (
            <g key={tick}>
              <line
                x1={MARGIN.left}
                x2={plotRight}
                y1={y(tick)}
                y2={y(tick)}
                className="stroke-slate-200"
              />
              <text
                x={MARGIN.left - 8}
                y={y(tick)}
                dy="0.32em"
                textAnchor="end"
                className="fill-slate-500 text-xs tabular-nums"
              >
                {tick.toFixed(1)}
              </text>
            </g>
          ))}
          {cuts.map((cut) => {
            const from = x(Date.parse(cut.after));
            return (
              <rect
                key={cut.after}
                x={from}
                y={MARGIN.top}
                width={Math.max(4, x(Date.parse(cut.before)) - from)}
                height={plotBottom - MARGIN.top}
                fill={CUT}
                fillOpacity={0.35}
              />
            );
          })}
          {months.map((time, i) => (
            <g key={time}>
              <line
                x1={x(time)}
                x2={x(time)}
                y1={plotBottom}
                y2={plotBottom + 5}
                className="stroke-slate-300"
              />
              <text
                x={x(time)}
                y={HEIGHT - 6}
                textAnchor="middle"
                className="fill-slate-500 text-xs"
              >
                {i % labelEvery === 0 && `1 ${monthLabel.format(time)}`}
              </text>
            </g>
          ))}
          {point && (
            <line
              x1={x(point.time)}
              x2={x(point.time)}
              y1={MARGIN.top}
              y2={plotBottom}
              className="stroke-slate-400"
            />
          )}
          <path
            d={path}
            fill="none"
            stroke={LINE}
            strokeWidth={2}
            strokeLinejoin="round"
            strokeLinecap="round"
          />
          {points.map((p, i) => (
            <circle
              key={p.time}
              cx={x(p.time)}
              cy={y(p.value)}
              r={i === active ? 6 : 4}
              fill={p.earlierOutline ? "white" : LINE}
              stroke={p.earlierOutline ? LINE : "white"}
              strokeWidth={2}
            />
          ))}
        </svg>
      )}
      {point && width > 0 && (
        <div
          role="status"
          className="pointer-events-none absolute top-0 rounded-md border bg-white px-3 py-2 text-sm whitespace-nowrap shadow-sm"
          style={
            x(point.time) > width / 2
              ? { right: width - x(point.time) + 12 }
              : { left: x(point.time) + 12 }
          }
        >
          <span className="font-semibold tabular-nums">{point.value.toFixed(2)}</span>{" "}
          <span className="text-slate-500">{formatDay(point.time)}</span>
        </div>
      )}
    </div>
  );
}
