"use client";

import Link from "next/link";
import { useState } from "react";

import { useSave } from "@/components/dashboard/use-save";
import { Button } from "@/components/ui/button";
import type { PlotOut } from "@/lib/api-schemas";

interface Props {
  plot: PlotOut;
  sections: PlotOut[];
}

export function RemoveSections({ plot, sections }: Props) {
  const { save, saving, error } = useSave();
  const [asking, setAsking] = useState(false);

  return (
    <div className="max-w-prose space-y-4">
      <ul className="space-y-1">
        {sections.map((section) => (
          <li key={section.id}>
            {section.name}, {section.area_ha.toFixed(2)} hectares
          </li>
        ))}
      </ul>
      <p className="text-sm text-slate-600">
        To rename a section or move its corners, choose Edit next to it on the
        dashboard. To divide the plot differently, remove the sections first and
        then split it again.
      </p>
      {asking && (
        <p role="alert">
          This deletes the sections and their charts. {plot.name} itself and its own
          readings stay. If you split it again, the readings of the past year are
          collected again overnight.
        </p>
      )}
      {error && (
        <p className="text-sm text-red-600" role="alert">
          {error}
        </p>
      )}
      <div className="flex gap-2">
        {asking ? (
          <Button
            variant="destructive"
            disabled={saving}
            onClick={() => save(`/api/plots/${plot.id}/sections`, "DELETE")}
          >
            {saving ? "Removing..." : "Yes, remove them"}
          </Button>
        ) : (
          <Button variant="outline" onClick={() => setAsking(true)}>
            Remove the sections
          </Button>
        )}
        <Button asChild variant="outline">
          <Link href="/dashboard">{asking ? "Keep them" : "Back"}</Link>
        </Button>
      </div>
    </div>
  );
}
