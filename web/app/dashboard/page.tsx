// Server component. Reads the current user and farm from the backend,
// then renders the dashboard shell. If the user has no farm yet, we show
// a "Create farm" affordance instead of the farm details view.

import Link from "next/link";
import { redirect } from "next/navigation";
import { z } from "zod";

import { CreateFarmCard } from "@/components/dashboard/create-farm-card";
import { FarmSummaryCard } from "@/components/dashboard/farm-summary-card";
import { LogoutButton } from "@/components/dashboard/logout-button";
import { PlotCard } from "@/components/dashboard/plot-card";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { FarmOut, ObservationOut, PlotOut, UserOut } from "@/lib/api-schemas";
import { BackendCallError, callBackend } from "@/lib/backend-client";
import { getAccessToken } from "@/lib/session";

// Every active plot on the farm, each with its satellite readings.
async function loadPlots(token: string) {
  const plots = z
    .array(PlotOut)
    .parse(await callBackend<unknown>("/api/v1/plots", { token }));
  return Promise.all(
    plots
      .filter((plot) => plot.active)
      .map(async (plot) => ({
        plot,
        observations: z
          .array(ObservationOut)
          .parse(
            await callBackend<unknown>(
              `/api/v1/plots/${plot.id}/observations`,
              { token },
            ),
          ),
      })),
  );
}

export default async function DashboardPage() {
  const token = await getAccessToken();
  if (!token) {
    redirect("/login");
  }

  // Load the current user.
  let user: UserOut;
  try {
    const raw = await callBackend<unknown>("/api/v1/users/me", { token });
    user = UserOut.parse(raw);
  } catch (error) {
    if (error instanceof BackendCallError && error.status === 401) {
      redirect("/login");
    }
    throw error;
  }

  // Load the farm if the user has one.
  let farm: FarmOut | null = null;
  if (user.farm_id) {
    try {
      const raw = await callBackend<unknown>("/api/v1/farms/me", { token });
      farm = FarmOut.parse(raw);
    } catch (error) {
      // If the farm lookup fails, keep going and show create-farm affordance.
      if (!(error instanceof BackendCallError && error.status === 404)) {
        throw error;
      }
    }
  }

  const plots = farm ? await loadPlots(token) : [];
  const canManagePlots = user.role !== "worker";

  return (
    <div className="min-h-screen bg-slate-50">
      <header className="border-b bg-white">
        <div className="mx-auto flex max-w-5xl items-center justify-between px-6 py-4">
          <div>
            <h1 className="text-lg font-semibold">Agroloxify</h1>
            <p className="text-sm text-slate-500">
              Signed in as {user.full_name} ({user.email ?? user.phone})
            </p>
          </div>
          <LogoutButton />
        </div>
      </header>

      <main className="mx-auto max-w-5xl space-y-6 px-6 py-8">
        {farm ? (
          <>
            {canManagePlots && plots.length === 0 && (
              <Card>
                <CardHeader>
                  <CardTitle>Add your first plot</CardTitle>
                  <CardDescription>
                    Mark your land on a map. Satellite readings start after the
                    next cloud-free image.
                  </CardDescription>
                </CardHeader>
                <CardFooter>
                  <Button asChild>
                    <Link href="/dashboard/plots/new">Add a plot</Link>
                  </Button>
                </CardFooter>
              </Card>
            )}
            {canManagePlots && plots.length > 0 && (
              <div className="flex justify-end">
                <Button asChild variant="outline">
                  <Link href="/dashboard/plots/new">Add a plot</Link>
                </Button>
              </div>
            )}
            {plots.map(({ plot, observations }) => (
              <PlotCard
                key={plot.id}
                plot={plot}
                observations={observations}
                canEdit={canManagePlots}
              />
            ))}
            <FarmSummaryCard farm={farm} hasPlots={plots.length > 0} />
          </>
        ) : (
          <CreateFarmCard />
        )}
      </main>
    </div>
  );
}
