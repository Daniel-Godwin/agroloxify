// Server-side login proxy.
// The browser POSTs credentials to this route; we forward them to the
// FastAPI backend, then set the returned JWTs as httpOnly cookies.
// The browser never sees or touches the token directly.

import { NextResponse } from "next/server";
import { z } from "zod";

import { LoginResponse } from "@/lib/api-schemas";
import { BackendCallError, callBackend } from "@/lib/backend-client";
import { startSession } from "@/lib/session";

const LoginRequest = z.object({
  identifier: z.string().min(1),
  password: z.string().min(1),
});

export async function POST(request: Request) {
  let parsed: z.infer<typeof LoginRequest>;
  try {
    parsed = LoginRequest.parse(await request.json());
  } catch {
    return NextResponse.json(
      { code: "validation_error", message: "Missing identifier or password." },
      { status: 400 },
    );
  }

  try {
    const backendResponse = await callBackend<unknown>("/api/v1/auth/login", {
      method: "POST",
      body: { identifier: parsed.identifier, password: parsed.password },
      visitor: request,
    });

    const tokens = LoginResponse.parse(backendResponse);
    await startSession(tokens);

    return NextResponse.json({ ok: true });
  } catch (error) {
    if (error instanceof BackendCallError) {
      return NextResponse.json(
        { code: error.code, message: error.message },
        { status: error.status },
      );
    }
    return NextResponse.json(
      { code: "internal_error", message: "Could not sign you in. Try again in a minute." },
      { status: 500 },
    );
  }
}
