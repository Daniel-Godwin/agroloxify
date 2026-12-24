"use client";

// Posts to our /api/auth/login route, which calls the backend and sets the
// session cookies.

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import {
  FormError,
  PasswordField,
  SlowServerNote,
  TextField,
} from "@/components/auth/fields";
import { Button } from "@/components/ui/button";

export function LoginForm() {
  const router = useRouter();
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function onSubmit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    setSubmitting(true);

    try {
      const response = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ identifier, password }),
      });

      if (!response.ok) {
        const payload = await response.json().catch(() => ({}));
        setError(payload.message ?? "Could not sign you in. Try again.");
        return;
      }

      router.push("/dashboard");
      router.refresh();
    } catch {
      setError("Could not reach the server. Check your connection.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <form onSubmit={onSubmit} className="space-y-5">
      <TextField
        id="identifier"
        label="Email or phone"
        autoComplete="username"
        autoCapitalize="none"
        spellCheck={false}
        value={identifier}
        onChange={(e) => setIdentifier(e.target.value)}
        required
        disabled={submitting}
      />
      <PasswordField
        id="password"
        label="Password"
        autoComplete="current-password"
        value={password}
        onChange={(e) => setPassword(e.target.value)}
        required
        disabled={submitting}
      />
      <p className="text-right">
        <Link
          href="/forgot-password"
          className="font-medium text-primary underline"
        >
          Forgot password?
        </Link>
      </p>
      <FormError message={error} />
      <Button
        type="submit"
        className="h-12 w-full text-base"
        disabled={submitting}
      >
        {submitting ? "Signing in..." : "Sign in"}
      </Button>
      <SlowServerNote submitting={submitting} />
    </form>
  );
}
