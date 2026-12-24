import { redirect } from "next/navigation";

import { getAccessToken, signInPath } from "@/lib/session";

// Traffic cop: authenticated users go to the dashboard, everyone else to login.
export default async function Home() {
  const token = await getAccessToken();
  if (token) {
    redirect("/dashboard");
  }
  redirect(await signInPath("/dashboard"));
}
