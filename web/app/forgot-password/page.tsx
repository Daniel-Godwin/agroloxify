"use client";

import Link from "next/link";
import { useState } from "react";

import { AuthCard } from "@/components/auth-card";
import { FormError, SlowServerNote, TextField } from "@/components/auth/fields";
import { Button } from "@/components/ui/button";
import { postJson } from "@/lib/post-json";

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [sent, setSent] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function onSubmit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    setSubmitting(true);
    const problem = await postJson("/api/auth/forgot-password", { email });
    setSubmitting(false);
    setError(problem);
    setSent(problem === null);
  }

  if (sent) {
    return (
      <AuthCard
        title="Check your email"
        description={`If ${email.trim()} has an account, a link to choose a new password is on its way.`}
      >
        <p className="text-stone-700">
          The link works for 1 hour. If nothing arrives in a few minutes, look
          in your spam folder.
        </p>
        <Button asChild variant="outline" className="h-12 w-full text-base">
          <Link href="/login">Back to sign in</Link>
        </Button>
      </AuthCard>
    );
  }

  return (
    <AuthCard
      title="Reset your password"
      description="Enter your email address and we will send you a link."
    >
      <form onSubmit={onSubmit} className="space-y-5">
        <TextField
          id="email"
          label="Email"
          type="email"
          autoComplete="username"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          required
          disabled={submitting}
        />
        <FormError message={error} />
        <Button type="submit" className="h-12 w-full text-base" disabled={submitting}>
          {submitting ? "Sending..." : "Send me a link"}
        </Button>
        <SlowServerNote submitting={submitting} />
      </form>
      <p>
        <Link href="/login" className="font-medium text-primary underline">
          Back to sign in
        </Link>
      </p>
    </AuthCard>
  );
}
