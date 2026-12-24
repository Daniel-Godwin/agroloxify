"use client";

// Opened from the emailed link.

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { AuthCard } from "@/components/auth-card";
import {
  FormError,
  PasswordField,
  SlowServerNote,
} from "@/components/auth/fields";
import { Button } from "@/components/ui/button";
import { postJson, tokenFromLink } from "@/lib/post-json";

export default function ResetPasswordPage() {
  const router = useRouter();
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function onSubmit(event: React.FormEvent) {
    event.preventDefault();
    const token = tokenFromLink();
    if (!token) {
      setError("This link is incomplete. Open it from the email again.");
      return;
    }
    setError(null);
    setSubmitting(true);
    const problem = await postJson("/api/auth/reset-password", {
      token,
      password,
    });
    setSubmitting(false);
    setError(problem);
    if (problem === null) {
      router.replace("/dashboard");
      router.refresh();
    }
  }

  return (
    <AuthCard
      title="Choose a new password"
      description="This signs you out everywhere else."
    >
      <form onSubmit={onSubmit} className="space-y-5">
        <PasswordField
          id="password"
          label="New password"
          hint="Use at least 10 characters."
          autoComplete="new-password"
          minLength={10}
          maxLength={128}
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          required
          disabled={submitting}
        />
        <FormError message={error} />
        {error && (
          <p>
            <Link
              href="/forgot-password"
              className="font-medium text-primary underline"
            >
              Get a new link
            </Link>
          </p>
        )}
        <Button type="submit" className="h-12 w-full text-base" disabled={submitting}>
          {submitting ? "Saving..." : "Save and sign in"}
        </Button>
        <SlowServerNote submitting={submitting} />
      </form>
    </AuthCard>
  );
}
