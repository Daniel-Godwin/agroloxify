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
import type { ObservationOut, PlotOut } from "@/lib/api-schemas";
import { describeChange, formatDay, greennessSeries } from "@/lib/greenness";

interface Props {
  plot: PlotOut;
  observations: ObservationOut[];
  canEdit: boolean;
}

export function PlotCard({ plot, observations, canEdit }: Props) {
  const points = greennessSeries(observations);
  const latest = points.at(-1);
  const change = describeChange(points);
  const outdated = points.filter((p) => p.earlierOutline).length;
  const crop = plot.crop && plot.crop[0].toUpperCase() + plot.crop.slice(1);

  return (
    <Card>
      <CardHeader>
        <CardTitle>{plot.name}</CardTitle>
        <CardDescription>
          {crop ? `${crop} · ` : ""}
          {plot.boundary_is_approximate ? "about " : ""}
          {plot.area_ha.toFixed(1)} hectares
        </CardDescription>
        {canEdit && (
          <CardAction>
            <Button asChild variant="outline" size="sm">
              <Link
                href={`/dashboard/plots/${plot.id}/edit`}
                aria-label={`Edit ${plot.name}`}
              >
                Edit
              </Link>
            </Button>
          </CardAction>
        )}
      </CardHeader>

      <CardContent className="grid gap-8 lg:grid-cols-[2fr_3fr]">
        <div className="space-y-2">
          <PlotMap
            name={plot.name}
            boundary={plot.boundary}
            approximate={plot.boundary_is_approximate}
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

          {latest ? (
            <>
              <p>
                <span className="text-3xl font-semibold">
                  {latest.value.toFixed(2)}
                </span>{" "}
                <span className="text-sm text-slate-600">
                  on {formatDay(latest.time)}
                  {change ? `. ${change}.` : ""}
                </span>
              </p>
              <GreennessChart points={points} />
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
          ) : (
            <p className="text-sm text-slate-600">
              No satellite readings yet. They appear after the first cloud-free
              image of this plot.
            </p>
          )}
        </div>
      </CardContent>
    </Card>
  );
}
