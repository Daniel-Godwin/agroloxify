import Link from "next/link";

import { GreennessChart } from "@/components/dashboard/greenness-chart";
import { PlotMap } from "@/components/dashboard/plot-map";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import type { ObservationOut, PlotOut, PossibleCutOut } from "@/lib/api-schemas";
import {
  dateRange,
  describeChange,
  describeCut,
  formatDay,
  greennessSeries,
} from "@/lib/greenness";

export interface PlotWithReadings {
  plot: PlotOut;
  observations: ObservationOut[];
  possibleCuts: PossibleCutOut[];
}

interface Props {
  whole: PlotWithReadings;
  sections: PlotWithReadings[];
  canEdit: boolean;
}

export function PlotCard({ whole, sections, canEdit }: Props) {
  const { plot } = whole;
  const crop = plot.crop && plot.crop[0].toUpperCase() + plot.crop.slice(1);
  // One range for all sections, so that their charts can be compared.
  const range = dateRange(
    sections.flatMap((s) => greennessSeries(s.observations)),
    sections.flatMap((s) => s.possibleCuts),
  );

  return (
    <Card>
      <CardHeader>
        <CardTitle>{plot.name}</CardTitle>
        <CardDescription>
          {crop ? `${crop} · ` : ""}
          {plot.boundary_is_approximate ? "about " : ""}
          {plot.area_ha.toFixed(1)} hectares
          {sections.length > 0 ? ` in ${sections.length} sections` : ""}
        </CardDescription>
        {canEdit && (
          <CardAction>
            <div className="flex gap-2">
              <Button asChild variant="outline" size="sm">
                <Link href={`/dashboard/plots/${plot.id}/split`}>
                  {sections.length > 0 ? "Sections" : "Split this plot"}
                </Link>
              </Button>
              <EditButton plot={plot} />
            </div>
          </CardAction>
        )}
      </CardHeader>

      <CardContent className="grid gap-8 lg:grid-cols-[2fr_3fr]">
        <div className="space-y-2">
          <PlotMap
            name={plot.name}
            boundary={plot.boundary}
            approximate={plot.boundary_is_approximate}
            sections={sections.map((s) => ({
              label: sectionLabel(s.plot, plot),
              boundary: s.plot.boundary,
            }))}
          />
          {plot.boundary_is_approximate && (
            <p className="text-sm text-slate-600">
              The dashed outline is approximate, so the readings may include land
              outside this plot. Exact corner points will fix this.
            </p>
          )}
        </div>

        <div className="min-w-0 space-y-4">
          <div>
            <h3 className="font-medium">Greenness from satellite</h3>
            <p className="text-sm text-slate-600">
              NDVI, from 0 (bare soil) to 1 (dense green plants)
            </p>
          </div>

          {sections.length === 0 ? (
            <Greenness readings={whole} />
          ) : (
            <>
              {sections.map((section) => (
                <section
                  key={section.plot.id}
                  aria-label={section.plot.name}
                  className="space-y-4 border-t pt-4"
                >
                  <div className="flex items-start justify-between gap-4">
                    <div>
                      <h4 className="font-medium">{section.plot.name}</h4>
                      <p className="text-sm text-slate-600">
                        {section.plot.area_ha.toFixed(1)} hectares
                      </p>
                    </div>
                    {canEdit && <EditButton plot={section.plot} />}
                  </div>
                  <Greenness readings={section} range={range} />
                </section>
              ))}
              <details className="border-t pt-4 text-sm">
                <summary className="cursor-pointer text-slate-600">
                  Show the average of the whole plot
                </summary>
                <div className="mt-4 space-y-4 text-base">
                  <Greenness readings={{ ...whole, possibleCuts: [] }} />
                </div>
              </details>
            </>
          )}
        </div>
      </CardContent>
    </Card>
  );
}

/** "Main plot north" on the map of "Main plot" is just "north". */
function sectionLabel(section: PlotOut, whole: PlotOut): string {
  return section.name.startsWith(`${whole.name} `)
    ? section.name.slice(whole.name.length + 1)
    : section.name;
}

function EditButton({ plot }: { plot: PlotOut }) {
  return (
    <Button asChild variant="outline" size="sm">
      <Link
        href={`/dashboard/plots/${plot.id}/edit`}
        aria-label={`Edit ${plot.name}`}
      >
        Edit
      </Link>
    </Button>
  );
}

function Greenness({
  readings: { observations, possibleCuts },
  range,
}: {
  readings: PlotWithReadings;
  range?: [from: number, to: number];
}) {
  const points = greennessSeries(observations);
  const latest = points.at(-1);
  if (!latest) {
    return (
      <p className="text-sm text-slate-600">
        No satellite readings yet. They are collected every night, and the first
        night also brings in the past year.
      </p>
    );
  }

  const change = describeChange(points);
  const outdated = points.filter((p) => p.earlierOutline).length;
  return (
    <>
      <p>
        <span className="text-3xl font-semibold">{latest.value.toFixed(2)}</span>{" "}
        <span className="text-sm text-slate-600">
          on {formatDay(latest.time)}
          {change ? `. ${change}.` : ""}
        </span>
      </p>
      <GreennessChart
        points={points}
        cuts={possibleCuts}
        range={range ?? dateRange(points, possibleCuts)}
      />
      {possibleCuts.length > 0 && (
        <div className="space-y-1 text-sm">
          {possibleCuts.map((cut) => (
            <p key={cut.after}>
              <span
                aria-hidden="true"
                className="mr-2 inline-block size-3 rounded-sm bg-amber-500/50 align-[-1px]"
              />
              <span className="font-medium">Possible cut</span> {describeCut(cut)}
            </p>
          ))}
          <p className="text-slate-600">
            The radar signal fell suddenly here, as it can after a harvest.
            Clearing, ploughing or flooding can look the same, so this is a hint,
            not a confirmed harvest.
          </p>
        </div>
      )}
      {outdated > 0 && (
        <p className="text-sm text-slate-600">
          {outdated === points.length
            ? "These readings were"
            : "Readings shown as hollow dots were"}{" "}
          measured on this plot&apos;s earlier outline.
        </p>
      )}
      <details className="text-sm">
        <summary className="cursor-pointer text-slate-600">
          Show all {points.length} readings
        </summary>
        <table className="mt-2 w-full max-w-xs tabular-nums">
          <thead className="text-left text-slate-500">
            <tr>
              <th className="py-1 font-normal">Image date</th>
              <th className="py-1 text-right font-normal">Greenness</th>
            </tr>
          </thead>
          <tbody>
            {points.toReversed().map((p) => (
              <tr key={p.time} className="border-t">
                <td className="py-1">{formatDay(p.time)}</td>
                <td className="py-1 text-right">{p.value.toFixed(2)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </>
  );
}
