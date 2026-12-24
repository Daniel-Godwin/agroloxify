// Turns a failed backend call into the reply our own API routes send.

import { NextResponse } from "next/server";

import { BackendCallError } from "./backend-client";

export function errorResponse(error: unknown, fallback: string) {
  if (error instanceof BackendCallError) {
    // Errors without a code of ours carry no message we can show.
    const message = error.code === "unknown_error" ? fallback : error.message;
    return NextResponse.json(
      { code: error.code, message },
      { status: error.status },
    );
  }
  return NextResponse.json(
    { code: "internal_error", message: fallback },
    { status: 500 },
  );
}

export function badRequest(message: string) {
  return NextResponse.json(
    { code: "validation_error", message },
    { status: 400 },
  );
}
