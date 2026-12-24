"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

/** Sends a change to one of our own routes, then returns to the dashboard. */
export function useSave() {
  const router = useRouter();
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function save(url: string, method: "POST" | "DELETE", body?: unknown) {
    setError(null);
    setSaving(true);
    try {
      const response = await fetch(url, {
        method,
        headers: { "Content-Type": "application/json" },
        body: body === undefined ? undefined : JSON.stringify(body),
      });
      if (response.ok) {
        router.push("/dashboard");
        router.refresh();
        return;
      }
      const payload = await response.json().catch(() => ({}));
      setError(
        response.status === 401
          ? "Your sign-in has expired. Sign in again in a new tab, then come back and try again."
          : (payload.message ?? "Could not save this."),
      );
    } catch {
      setError("Could not reach the server. Check your connection.");
    } finally {
      setSaving(false);
    }
  }

  return { save, saving, error };
}
