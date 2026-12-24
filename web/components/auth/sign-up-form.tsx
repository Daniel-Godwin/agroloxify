"use client";

// Posts to our /api/auth/register route, which creates the account and signs
// the owner in. The dashboard then asks for the farm's details.

import { useRouter } from "next/navigation";
import { useState } from "react";

import {
  FormError,
  PasswordField,
  SlowServerNote,
  TextField,
} from "@/components/auth/fields";
import { Button } from "@/components/ui/button";

export function SignUpForm() {
  const router = useRouter();
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function onSubmit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    setSubmitting(true);

    try {
      const response = await fetch("/api/auth/register", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ full_name: fullName, email, password }),
      });
      const payload = await response.json().catch(() => ({}));

      if (!response.ok) {
        setError(payload.message ?? "Could not create your account.");
        return;
      }

      router.push(payload.signed_in ? "/dashboard" : "/login");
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
        id="full-name"
        label="Full name"
        autoComplete="name"
        maxLength={200}
        value={fullName}
        onChange={(e) => setFullName(e.target.value)}
        required
        disabled={submitting}
      />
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
      <PasswordField
        id="password"
        label="Password"
        hint="At least 10 characters. Use one you don't use anywhere else."
        autoComplete="new-password"
        minLength={10}
        maxLength={128}
        value={password}
        onChange={(e) => setPassword(e.target.value)}
        required
        disabled={submitting}
      />
      <FormError message={error} />
      <Button
        type="submit"
        className="h-12 w-full text-base"
        disabled={submitting}
      >
        {submitting ? "Creating your account..." : "Create account"}
      </Button>
      <SlowServerNote submitting={submitting} />
    </form>
  );
}
