// Server-side sign-up. Creates the owner account on the backend, then signs
// the new owner in by setting the same httpOnly cookies as the login route.

import { NextResponse } from "next/server";

import { LoginResponse, SignUpRequest } from "@/lib/api-schemas";
import { BackendCallError, callBackend } from "@/lib/backend-client";
import { startSession } from "@/lib/session";

export async function POST(request: Request) {
  const parsed = SignUpRequest.safeParse(
    await request.json().catch(() => null),
  );
  if (!parsed.success) {
    return NextResponse.json(
      { code: "validation_error", message: parsed.error.issues[0].message },
      { status: 400 },
    );
  }
  const { full_name, email, password } = parsed.data;

  try {
    await callBackend<unknown>("/api/v1/auth/register", {
      method: "POST",
      body: { full_name, email, password },
      visitor: request,
    });
  } catch (error) {
    if (error instanceof BackendCallError) {
      // FastAPI's own validation errors carry no message we can show.
      const message =
        error.status === 422
          ? "Please check that your email address is correct."
          : error.message;
      return NextResponse.json(
        { code: error.code, message },
        { status: error.status },
      );
    }
    return NextResponse.json(
      { code: "internal_error", message: "Could not create your account." },
      { status: 500 },
    );
  }

  // The account exists from here on, so a failure below must not read as a
  // failed sign-up: the page sends the owner to the login form instead.
  try {
    const tokens = LoginResponse.parse(
      await callBackend<unknown>("/api/v1/auth/login", {
        method: "POST",
        body: { identifier: email, password },
        visitor: request,
      }),
    );
    await startSession(tokens);
    return NextResponse.json({ signed_in: true }, { status: 201 });
  } catch {
    return NextResponse.json({ signed_in: false }, { status: 201 });
  }
}
