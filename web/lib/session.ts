// Server-side session helpers for reading and writing the auth cookie.
// The access token lives in an httpOnly cookie so browser JS cannot touch
// it, protecting against XSS token theft.

import { cookies } from "next/headers";

const ACCESS_TOKEN_COOKIE = "agrolox_access";

// Cookie lifetime mirrors backend JWT TTL (60 minutes default).
const ACCESS_TOKEN_MAX_AGE_SECONDS = 60 * 60;

export async function setAccessTokenCookie(token: string): Promise<void> {
  const store = await cookies();
  store.set(ACCESS_TOKEN_COOKIE, token, {
    httpOnly: true,
    secure: process.env.NODE_ENV === "production",
    sameSite: "lax",
    path: "/",
    maxAge: ACCESS_TOKEN_MAX_AGE_SECONDS,
  });
}

export async function getAccessToken(): Promise<string | null> {
  const store = await cookies();
  return store.get(ACCESS_TOKEN_COOKIE)?.value ?? null;
}

export async function clearAccessTokenCookie(): Promise<void> {
  const store = await cookies();
  store.delete(ACCESS_TOKEN_COOKIE);
}
