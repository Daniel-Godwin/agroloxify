// Turns stored satellite readings into the greenness (NDVI) series we show.

import type { ObservationOut, PossibleCutOut } from "./api-schemas";

export interface GreennessPoint {
  time: number; // midnight UTC of the day the image was taken
  value: number;
  earlierOutline: boolean; // measured before the plot's outline was changed
}

// Radar readings carry no NDVI, so they are left out.
export function greennessSeries(observations: ObservationOut[]): GreennessPoint[] {
  return observations
    .flatMap((o) =>
      o.ndvi_mean === null
        ? []
        : [
            {
              time: Date.parse(o.acquired_at),
              value: o.ndvi_mean,
              earlierOutline: o.on_earlier_outline,
            },
          ],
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

/** "between 15 Feb 2026 and 20 Feb 2026" */
export function describeCut(cut: PossibleCutOut): string {
  return `between ${formatDay(Date.parse(cut.after))} and ${formatDay(Date.parse(cut.before))}`;
}

/** The dates a set of charts should cover, so that they line up. */
export function dateRange(
  points: GreennessPoint[],
  cuts: PossibleCutOut[],
): [from: number, to: number] {
  const times = points
    .map((p) => p.time)
    .concat(cuts.flatMap((c) => [Date.parse(c.after), Date.parse(c.before)]));
  return [Math.min(...times), Math.max(...times)];
}

export function describeChange(points: GreennessPoint[]): string | null {
  const last = points.at(-1);
  // Readings on different outlines cover different land, so don't compare them.
  const first = points.find((p) => p.earlierOutline === last?.earlierOutline);
  if (!first || !last || first === last) return null;
  // Compare the rounded numbers the reader sees, so the sum always adds up.
  const change = Number(last.value.toFixed(2)) - Number(first.value.toFixed(2));
  const size = Math.abs(change).toFixed(2);
  if (size === "0.00") return `Unchanged since ${formatDay(first.time)}`;
  return `${change < 0 ? "Down" : "Up"} ${size} since ${formatDay(first.time)}`;
}
