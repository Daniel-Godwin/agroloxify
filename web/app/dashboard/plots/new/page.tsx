import { PlotForm } from "@/components/dashboard/plot-form";
import type { Corner } from "@/lib/geo";
import { loadPlotsToManage } from "@/lib/load-plots";

export default async function NewPlotPage() {
  const plots = await loadPlotsToManage("/dashboard/plots/new");
  const start = (plots[0]?.boundary.coordinates[0][0] ?? null) as Corner | null;

  return (
    <div className="min-h-screen bg-slate-50">
      <main className="mx-auto max-w-5xl space-y-6 px-4 py-8 sm:px-6">
        <h1 className="text-2xl font-semibold">Add a plot</h1>
        <PlotForm start={start} />
      </main>
    </div>
  );
}
