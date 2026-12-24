import { redirect } from "next/navigation";
import { z } from "zod";

import { AddPlotForm } from "@/components/dashboard/add-plot-form";
import { PlotOut, UserOut } from "@/lib/api-schemas";
import { BackendCallError, callBackend } from "@/lib/backend-client";
import type { Corner } from "@/lib/geo";
import { getAccessToken } from "@/lib/session";

async function load(token: string) {
  try {
    const user = UserOut.parse(
      await callBackend<unknown>("/api/v1/users/me", { token }),
    );
    if (!user.farm_id || user.role === "worker") return null;
    return z
      .array(PlotOut)
      .parse(await callBackend<unknown>("/api/v1/plots", { token }));
  } catch (error) {
    if (error instanceof BackendCallError && error.status === 401) {
      redirect("/login");
    }
    throw error;
  }
}

export default async function NewPlotPage() {
  const token = await getAccessToken();
  if (!token) {
    redirect("/login");
  }

  const plots = await load(token);
  if (!plots) {
    redirect("/dashboard"); // no farm yet, or not allowed to add plots
  }
  const start = (plots[0]?.boundary.coordinates[0][0] ?? null) as Corner | null;

  return (
    <div className="min-h-screen bg-slate-50">
      <main className="mx-auto max-w-5xl space-y-6 px-4 py-8 sm:px-6">
        <h1 className="text-2xl font-semibold">Add a plot</h1>
        <AddPlotForm start={start} />
      </main>
    </div>
  );
}
