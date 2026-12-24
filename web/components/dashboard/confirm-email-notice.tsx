"use client";

import { useState } from "react";

import { Button } from "@/components/ui/button";
import { postJson } from "@/lib/post-json";

export function ConfirmEmailNotice({ email }: { email: string }) {
  const [sending, setSending] = useState(false);
  const [sent, setSent] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function onClick() {
    setError(null);
    setSending(true);
    const problem = await postJson("/api/auth/resend-verification", {});
    setSending(false);
    setError(problem);
    setSent(problem === null);
  }

  return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-amber-300 bg-amber-50 px-4 py-3">
      <p className="text-sm text-amber-900" role="status">
        {error ??
          (sent
            ? `Sent. Open the link in the email to ${email}.`
            : `Please confirm that ${email} is your email address. We need it if you ever forget your password.`)}
      </p>
      {!sent && (
        <Button size="sm" variant="outline" onClick={onClick} disabled={sending}>
          {sending ? "Sending..." : "Email me a link"}
        </Button>
      )}
    </div>
  );
}
