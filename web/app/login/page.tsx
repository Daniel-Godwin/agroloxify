import type { Metadata } from "next";
import Link from "next/link";

import { AuthCard } from "@/components/auth-card";
import { LoginForm } from "@/components/auth/login-form";

export const metadata: Metadata = { title: "Sign in to Agroloxify" };

export default function LoginPage() {
  return (
    <AuthCard
      title="Sign in"
      description="See the latest satellite readings of your fields."
    >
      <LoginForm />
      <p className="text-stone-700">
        New to Agroloxify?{" "}
        <Link href="/signup" className="font-medium text-primary underline">
          Create account
        </Link>
      </p>
    </AuthCard>
  );
}
