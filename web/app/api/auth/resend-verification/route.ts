import { NextResponse } from "next/server";

import { callBackend } from "@/lib/backend-client";
import { errorResponse } from "@/lib/error-response";
import { getOrRefreshAccessToken } from "@/lib/session";

export async function POST() {
  const token = await getOrRefreshAccessToken();
  if (!token) {
    return NextResponse.json(
      { code: "authentication_error", message: "Not signed in." },
      { status: 401 },
    );
  }

  try {
    await callBackend<unknown>("/api/v1/auth/resend-verification", {
      method: "POST",
      token,
    });
    return NextResponse.json({ ok: true });
  } catch (error) {
    return errorResponse(error, "Could not send the email. Try again later.");
  }
}
