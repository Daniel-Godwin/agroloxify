import { notFound } from "next/navigation";

import { PlotForm } from "@/components/dashboard/plot-form";
import { loadPlotsToManage } from "@/lib/load-plots";

export default async function EditPlotPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  const plots = await loadPlotsToManage(
    `/dashboard/plots/${encodeURIComponent(id)}/edit`,
  );
  const plot = plots.find((p) => p.id === id);
  if (!plot) notFound();

  return (
    <div className="min-h-screen bg-slate-50">
      <main className="mx-auto max-w-5xl space-y-6 px-4 py-8 sm:px-6">
        <h1 className="text-2xl font-semibold">Edit {plot.name}</h1>
        {plots.some((p) => p.part_of_id === id) && (
          <p className="text-slate-600">
            The sections of this plot keep their own corners if you move these.
          </p>
        )}
        <PlotForm plot={plot} />
      </main>
    </div>
  );
}
