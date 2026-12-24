// Reissue the access token so the fresh farm binding shows up without
// requiring the user to log out and back in.

import { NextResponse } from "next/server";

import { AccessTokenOnly } from "@/lib/api-schemas";
import { BackendCallError, callBackend } from "@/lib/backend-client";
import { getOrRefreshAccessToken, setAccessTokenCookie } from "@/lib/session";

export async function POST() {
  const token = await getOrRefreshAccessToken();
  if (!token) {
    return NextResponse.json(
      { code: "authentication_error", message: "Not signed in." },
      { status: 401 },
    );
  }

  try {
    const backendResponse = await callBackend<unknown>(
      "/api/v1/auth/reissue",
      { method: "POST", token },
    );
    const parsed = AccessTokenOnly.parse(backendResponse);
    await setAccessTokenCookie(parsed.access_token);
    return NextResponse.json({ ok: true });
  } catch (error) {
    if (error instanceof BackendCallError) {
      return NextResponse.json(
        { code: error.code, message: error.message },
        { status: error.status },
      );
    }
    return NextResponse.json(
      { code: "internal_error", message: "Could not reissue token." },
      { status: 500 },
    );
  }
}
