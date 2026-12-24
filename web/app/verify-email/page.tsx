"use client";

// Opened from the emailed link. Confirming takes a press of the button because
// mail filters open links by themselves.

import Link from "next/link";
import { useState } from "react";

import { AuthCard } from "@/components/auth-card";
import { FormError, SlowServerNote } from "@/components/auth/fields";
import { Button } from "@/components/ui/button";
import { postJson, tokenFromLink } from "@/lib/post-json";

export default function VerifyEmailPage() {
  const [submitting, setSubmitting] = useState(false);
  const [confirmed, setConfirmed] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function onConfirm() {
    setError(null);
    setSubmitting(true);
    const problem = await postJson("/api/auth/verify-email", {
      token: tokenFromLink(),
    });
    setSubmitting(false);
    setError(problem);
    setConfirmed(problem === null);
  }

  if (confirmed) {
    return (
      <AuthCard title="Email confirmed" description="Thank you. You are all set.">
        <Button asChild className="h-12 w-full text-base">
          <Link href="/dashboard">Go to your dashboard</Link>
        </Button>
      </AuthCard>
    );
  }

  return (
    <AuthCard
      title="Confirm your email"
      description="So we can reach you if you ever forget your password."
    >
      <FormError
        message={
          error && `${error} You can ask for a new link on your dashboard.`
        }
      />
      <Button className="h-12 w-full text-base" onClick={onConfirm} disabled={submitting}>
        {submitting ? "Confirming..." : "Confirm my email"}
      </Button>
      <SlowServerNote submitting={submitting} />
    </AuthCard>
  );
}
