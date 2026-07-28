// Server-side logout — clears the auth cookie. No backend call needed
// because JWTs are stateless; we just stop trusting them locally.

import { NextResponse } from "next/server";

import { clearAccessTokenCookie } from "@/lib/session";

export async function POST() {
  await clearAccessTokenCookie();
  return NextResponse.json({ ok: true });
}
