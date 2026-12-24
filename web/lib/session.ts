// Server-side session helpers for reading and writing the auth cookies.
// Both tokens live in httpOnly cookies so browser JS cannot touch them,
// protecting against XSS token theft.
//
// The access token goes with every API call and lasts an hour. The refresh
// token only buys new access tokens, and keeps the owner signed in for 30 days.

import { cookies } from "next/headers";

import { AccessTokenOnly, type LoginResponse } from "./api-schemas";
import { BackendCallError, callBackend } from "./backend-client";

const ACCESS_TOKEN_COOKIE = "agrolox_access";
const REFRESH_TOKEN_COOKIE = "agrolox_refresh";

// A little under the backend's 60 minutes, so the cookie goes before the token
// does and we never send one that is about to be refused.
const ACCESS_TOKEN_MAX_AGE_SECONDS = 55 * 60;

// Mirrors JWT_REFRESH_TTL_DAYS on the backend.
const REFRESH_TOKEN_MAX_AGE_SECONDS = 30 * 24 * 60 * 60;

async function setCookie(name: string, value: string, maxAge: number) {
  const store = await cookies();
  store.set(name, value, {
    httpOnly: true,
    secure: process.env.NODE_ENV === "production",
    sameSite: "lax",
    path: "/",
    maxAge,
  });
}

export async function setAccessTokenCookie(token: string): Promise<void> {
  await setCookie(ACCESS_TOKEN_COOKIE, token, ACCESS_TOKEN_MAX_AGE_SECONDS);
}

export async function startSession(tokens: LoginResponse): Promise<void> {
  await setAccessTokenCookie(tokens.access_token);
  await setCookie(
    REFRESH_TOKEN_COOKIE,
    tokens.refresh_token,
    REFRESH_TOKEN_MAX_AGE_SECONDS,
  );
}

export async function endSession(): Promise<void> {
  const store = await cookies();
  store.delete(ACCESS_TOKEN_COOKIE);
  store.delete(REFRESH_TOKEN_COOKIE);
}

/** For pages. They cannot set cookies, so without a token use `signInPath`. */
export async function getAccessToken(): Promise<string | null> {
  const store = await cookies();
  return store.get(ACCESS_TOKEN_COOKIE)?.value ?? null;
}

/**
 * Trades the refresh token for a new access token. Route handlers only,
 * because it sets a cookie.
 */
export async function refreshAccessToken(): Promise<string | null> {
  const store = await cookies();
  const refreshToken = store.get(REFRESH_TOKEN_COOKIE)?.value;
  if (!refreshToken) return null;

  try {
    const { access_token } = AccessTokenOnly.parse(
      await callBackend<unknown>("/api/v1/auth/refresh", {
        method: "POST",
        body: { refresh_token: refreshToken },
      }),
    );
    await setAccessTokenCookie(access_token);
    return access_token;
  } catch (error) {
    // Only a refusal ends the session. If the backend is down, keep it.
    if (error instanceof BackendCallError && error.status === 401) {
      await endSession();
    }
    return null;
  }
}

/** For route handlers: the access token, renewed first if it has run out. */
export async function getOrRefreshAccessToken(): Promise<string | null> {
  return (await getAccessToken()) ?? (await refreshAccessToken());
}

/**
 * Where a page sends a visitor whose access token is missing or refused: to
 * renew it and come back, or to the login form if there is nothing to renew.
 */
export async function signInPath(next: string): Promise<string> {
  const store = await cookies();
  return store.has(REFRESH_TOKEN_COOKIE)
    ? `/api/auth/refresh?next=${encodeURIComponent(next)}`
    : "/login";
}
