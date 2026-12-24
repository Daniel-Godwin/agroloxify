// Loads the farm's plots for the pages that add or change one. Server-side only.

import { redirect } from "next/navigation";
import { z } from "zod";

import { PlotOut, UserOut } from "./api-schemas";
import { BackendCallError, callBackend } from "./backend-client";
import { getAccessToken } from "./session";

/** Sends anyone who may not change plots, or has no farm yet, elsewhere. */
export async function loadPlotsToManage(): Promise<PlotOut[]> {
  const token = await getAccessToken();
  if (!token) redirect("/login");

  let user: UserOut;
  let plots: PlotOut[] = [];
  try {
    user = UserOut.parse(
      await callBackend<unknown>("/api/v1/users/me", { token }),
    );
    if (user.farm_id) {
      plots = z
        .array(PlotOut)
        .parse(await callBackend<unknown>("/api/v1/plots", { token }));
    }
  } catch (error) {
    if (error instanceof BackendCallError && error.status === 401) {
      redirect("/login");
    }
    throw error;
  }
  if (!user.farm_id || user.role === "worker") redirect("/dashboard");
  return plots;
}
