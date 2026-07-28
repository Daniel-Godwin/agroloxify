import { redirect } from "next/navigation";

import { getAccessToken } from "@/lib/session";

// Traffic cop: authenticated users go to the dashboard, everyone else to login.
export default async function Home() {
  const token = await getAccessToken();
  if (token) {
    redirect("/dashboard");
  }
  redirect("/login");
}
