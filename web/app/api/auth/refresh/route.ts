// Pages cannot set cookies, so they redirect here when the access token has
// run out. We renew it and send the visitor back to the page they wanted.

import { redirect } from "next/navigation";

import { refreshAccessToken } from "@/lib/session";

export async function GET(request: Request) {
  const next = new URL(request.url).searchParams.get("next") ?? "";
  const token = await refreshAccessToken();
  if (!token) redirect("/login");
  // Only our own pages, so a crafted link cannot send anyone elsewhere.
  redirect(/^\/dashboard(\/|$)/.test(next) ? next : "/dashboard");
}
