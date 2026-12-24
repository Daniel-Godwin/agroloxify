import { notFound } from "next/navigation";

import { RemoveSections } from "@/components/dashboard/remove-sections";
import { SplitForm } from "@/components/dashboard/split-form";
import { loadPlotsToManage } from "@/lib/load-plots";

export default async function SplitPlotPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  const plots = await loadPlotsToManage(
    `/dashboard/plots/${encodeURIComponent(id)}/split`,
  );
  const plot = plots.find((p) => p.id === id);
  if (!plot || plot.part_of_id) notFound();
  const sections = plots.filter((p) => p.part_of_id === id);

  return (
    <div className="min-h-screen bg-slate-50">
      <main className="mx-auto max-w-5xl space-y-6 px-4 py-8 sm:px-6">
        <h1 className="text-2xl font-semibold">
          {sections.length > 0 ? `Sections of ${plot.name}` : `Split ${plot.name}`}
        </h1>
        {sections.length > 0 ? (
          <RemoveSections plot={plot} sections={sections} />
        ) : (
          <SplitForm plot={plot} />
        )}
      </main>
    </div>
  );
}
