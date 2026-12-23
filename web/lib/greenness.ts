// Turns stored satellite readings into the greenness (NDVI) series we show.

import type { ObservationOut } from "./api-schemas";

export interface GreennessPoint {
  time: number; // midnight UTC of the day the image was taken
  value: number;
}

// Radar readings carry no NDVI, so they are left out.
export function greennessSeries(observations: ObservationOut[]): GreennessPoint[] {
  return observations
    .flatMap((o) =>
      o.ndvi_mean === null
        ? []
        : [{ time: Date.parse(o.acquired_at), value: o.ndvi_mean }],
    )
    .sort((a, b) => a.time - b.time);
}

// Image days are UTC dates. Formatting them in local time would show the
// previous day to anyone west of Greenwich.
const fullDate = new Intl.DateTimeFormat("en-GB", {
  day: "numeric",
  month: "short",
  year: "numeric",
  timeZone: "UTC",
});

export function formatDay(time: number): string {
  return fullDate.format(time);
}

export function describeChange(points: GreennessPoint[]): string | null {
  if (points.length < 2) return null;
  const first = points[0];
  const last = points[points.length - 1];
  // Compare the rounded numbers the reader sees, so the sum always adds up.
  const change = Number(last.value.toFixed(2)) - Number(first.value.toFixed(2));
  const size = Math.abs(change).toFixed(2);
  if (size === "0.00") return `Unchanged since ${formatDay(first.time)}`;
  return `${change < 0 ? "Down" : "Up"} ${size} since ${formatDay(first.time)}`;
}
