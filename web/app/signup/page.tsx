import type { Metadata } from "next";
import Link from "next/link";

import { AuthCard } from "@/components/auth-card";
import { SignUpForm } from "@/components/auth/sign-up-form";

export const metadata: Metadata = { title: "Create your Agroloxify account" };

export default function SignUpPage() {
  return (
    <AuthCard
      title="Create your account"
      description="Agroloxify shows farm owners how their crops are doing, from satellite images. You add your farm in the next step."
    >
      <SignUpForm />
      <p className="text-stone-700">
        Already have an account?{" "}
        <Link href="/login" className="font-medium text-primary underline">
          Sign in
        </Link>
      </p>
    </AuthCard>
  );
}
