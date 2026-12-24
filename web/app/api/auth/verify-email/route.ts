import { NextResponse } from "next/server";

import { VerifyEmailRequest } from "@/lib/api-schemas";
import { callBackend } from "@/lib/backend-client";
import { badRequest, errorResponse } from "@/lib/error-response";

export async function POST(request: Request) {
  const parsed = VerifyEmailRequest.safeParse(
    await request.json().catch(() => null),
  );
  if (!parsed.success) return badRequest("This link is incomplete.");

  try {
    await callBackend<unknown>("/api/v1/auth/verify-email", {
      method: "POST",
      body: parsed.data,
    });
    return NextResponse.json({ ok: true });
  } catch (error) {
    return errorResponse(error, "Could not confirm your email.");
  }
}
