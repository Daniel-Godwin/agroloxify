"use client";

import Link from "next/link";
import { useMemo, useState } from "react";

import { PlotDrawMap } from "@/components/dashboard/plot-draw-map";
import { useSave } from "@/components/dashboard/use-save";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import type { PlotOut } from "@/lib/api-schemas";
import {
  areaHectares,
  compassDirection,
  type Corner,
  middleLine,
  parseCoordinates,
  splitOutline,
} from "@/lib/geo";

// The backend refuses anything smaller, and looks for cuts from 0.5 ha.
const MIN_HECTARES = 0.05;
const MIN_HECTARES_FOR_CUTS = 0.5;

type Line = [Corner, Corner];
const asText = ([lng, lat]: Corner) => `${lat.toFixed(6)}, ${lng.toFixed(6)}`;

export function SplitForm({ plot }: { plot: PlotOut }) {
  const { save, saving, error } = useSave();
  const corners = useMemo(
    // GeoJSON repeats the first corner at the end.
    () => plot.boundary.coordinates[0].slice(0, -1) as Corner[],
    [plot],
  );
  const [line, setLine] = useState<Line>(() => middleLine(corners));
  const [texts, setTexts] = useState(() => line.map(asText));
  // Names follow the line until the owner types one.
  const [names, setNames] = useState<[string | null, string | null]>([null, null]);

  const parts = useMemo(() => splitOutline(corners, line), [corners, line]);
  const areas = useMemo(() => parts ?? [corners], [parts, corners]);
  const sections = parts?.map((part, i) => ({
    name:
      names[i] ?? `${plot.name} ${compassDirection(parts[1 - i], part)}`.slice(0, 120),
    corners: part,
    hectares: areaHectares(part),
  }));
  const tooSmall = sections?.some((s) => s.hectares < MIN_HECTARES) ?? false;
  const textsValid = texts.every((text) => parseCoordinates(text));

  function movePin(index: number, corner: Corner) {
    setLine((old) => old.map((c, i) => (i === index ? corner : c)) as Line);
    setTexts((old) => old.map((t, i) => (i === index ? asText(corner) : t)));
  }

  function typePin(index: number, text: string) {
    setTexts((old) => old.map((t, i) => (i === index ? text : t)));
    const corner = parseCoordinates(text);
    if (corner) {
      setLine((old) => old.map((c, i) => (i === index ? corner : c)) as Line);
    }
  }

  function onSubmit(event: React.FormEvent) {
    event.preventDefault();
    if (!sections) return;
    void save(`/api/plots/${plot.id}/sections`, "POST", {
      sections: sections.map((s) => ({
        name: s.name,
        boundary: { type: "Polygon", coordinates: [[...s.corners, s.corners[0]]] },
      })),
    });
  }

  return (
    <form onSubmit={onSubmit} className="grid gap-6 lg:grid-cols-[3fr_2fr]">
      <div className="min-w-0 space-y-4">
        <p className="text-slate-600">
          Split a plot if its parts are planted at different times or with different
          crops. Each section gets its own chart, so one doesn&apos;t hide the other.
        </p>
        <PlotDrawMap
          corners={line}
          onMove={movePin}
          start={null}
          target={null}
          areas={areas}
          label="Map for drawing the line that divides your plot"
        />
      </div>

      <div className="space-y-5">
        <div className="space-y-3">
          <h2 className="font-medium">Place the dividing line</h2>
          <p id="line-hint" className="text-sm text-slate-600">
            Drag the two pins so that the line runs between the parts. For an exact
            line, open Google Maps in satellite view, copy the coordinates of both
            ends and paste them here.
          </p>
          {texts.map((text, i) => (
            <div key={i} className="space-y-2">
              <Label htmlFor={`pin-${i}`}>Pin {i + 1}</Label>
              <Input
                id={`pin-${i}`}
                value={text}
                onChange={(e) => typePin(i, e.target.value)}
                aria-describedby="line-hint"
                aria-invalid={!parseCoordinates(text)}
              />
            </div>
          ))}
          {!textsValid && (
            <p className="text-sm text-red-600" role="alert">
              Enter latitude, then longitude, like 9.0765, 7.3986.
            </p>
          )}
        </div>

        {sections ? (
          sections.map((section, i) => (
            <div key={i} className="space-y-2">
              <Label htmlFor={`section-${i}`}>
                Section {i + 1}, {section.hectares.toFixed(2)} hectares
              </Label>
              <Input
                id={`section-${i}`}
                value={section.name}
                maxLength={120}
                required
                onChange={(e) =>
                  setNames((old) => {
                    const next: typeof old = [...old];
                    next[i] = e.target.value;
                    return next;
                  })
                }
              />
            </div>
          ))
        ) : (
          <p className="text-sm text-red-600" role="alert">
            The line has to cross the plot once, so that it makes two parts.
          </p>
        )}
        {tooSmall ? (
          <p className="text-sm text-red-600" role="alert">
            Each section needs at least {MIN_HECTARES} hectares.
          </p>
        ) : (
          sections?.some((s) => s.hectares < MIN_HECTARES_FOR_CUTS) && (
            <p className="text-sm text-slate-600">
              Possible cuts are only shown for sections of at least{" "}
              {MIN_HECTARES_FOR_CUTS} hectares, because radar is too coarse for
              smaller ones.
            </p>
          )
        )}

        <p className="text-sm text-slate-600">
          {plot.name} keeps its own readings. The charts of the sections fill in
          overnight, with the past year included.
        </p>
        {error && (
          <p className="text-sm text-red-600" role="alert">
            {error}
          </p>
        )}
        <div className="flex gap-2">
          <Button
            type="submit"
            disabled={
              saving ||
              !sections ||
              tooSmall ||
              !textsValid ||
              sections.some((s) => !s.name.trim())
            }
          >
            {saving ? "Saving..." : "Split this plot"}
          </Button>
          <Button asChild variant="outline">
            <Link href="/dashboard">Cancel</Link>
          </Button>
        </div>
      </div>
    </form>
  );
}
