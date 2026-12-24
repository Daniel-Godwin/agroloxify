// Asks the backend to email a reset link. The answer never says whether the
// address has an account.

import { NextResponse } from "next/server";

import { ForgotPasswordRequest } from "@/lib/api-schemas";
import { callBackend } from "@/lib/backend-client";
import { badRequest, errorResponse } from "@/lib/error-response";

export async function POST(request: Request) {
  const parsed = ForgotPasswordRequest.safeParse(
    await request.json().catch(() => null),
  );
  if (!parsed.success) return badRequest(parsed.error.issues[0].message);

  try {
    await callBackend<unknown>("/api/v1/auth/forgot-password", {
      method: "POST",
      body: parsed.data,
      visitor: request,
    });
    return NextResponse.json({ ok: true });
  } catch (error) {
    return errorResponse(error, "Could not send the email. Try again later.");
  }
}
