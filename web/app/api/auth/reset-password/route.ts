// Sets the new password, then signs the owner in with it.

import { NextResponse } from "next/server";

import { LoginResponse, ResetPasswordRequest } from "@/lib/api-schemas";
import { callBackend } from "@/lib/backend-client";
import { badRequest, errorResponse } from "@/lib/error-response";
import { startSession } from "@/lib/session";

export async function POST(request: Request) {
  const parsed = ResetPasswordRequest.safeParse(
    await request.json().catch(() => null),
  );
  if (!parsed.success) return badRequest(parsed.error.issues[0].message);

  try {
    const tokens = LoginResponse.parse(
      await callBackend<unknown>("/api/v1/auth/reset-password", {
        method: "POST",
        body: parsed.data,
      }),
    );
    await startSession(tokens);
    return NextResponse.json({ ok: true });
  } catch (error) {
    return errorResponse(error, "Could not change your password.");
  }
}
