// Server-side logout — clears the auth cookies. No backend call needed
// because JWTs are stateless; we just stop trusting them locally.

import { NextResponse } from "next/server";

import { endSession } from "@/lib/session";

export async function POST() {
  await endSession();
  return NextResponse.json({ ok: true });
}
