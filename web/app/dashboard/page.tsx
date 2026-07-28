// Server component. Reads the current user and farm from the backend,
// then renders the dashboard shell. If the user has no farm yet, we show
// a "Create farm" affordance instead of the farm details view.

import { redirect } from "next/navigation";

import { CreateFarmCard } from "@/components/dashboard/create-farm-card";
import { FarmSummaryCard } from "@/components/dashboard/farm-summary-card";
import { LogoutButton } from "@/components/dashboard/logout-button";
import { FarmOut, UserOut } from "@/lib/api-schemas";
import { BackendCallError, callBackend } from "@/lib/backend-client";
import { getAccessToken } from "@/lib/session";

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

      <main className="mx-auto max-w-5xl px-6 py-8">
        {farm ? (
          <FarmSummaryCard farm={farm} />
        ) : (
          <CreateFarmCard />
        )}
      </main>
    </div>
  );
}
