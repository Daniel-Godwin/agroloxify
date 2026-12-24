// Farms API proxy. The browser posts a farm payload here; we forward it
// to FastAPI with the auth cookie's JWT attached.

import { NextResponse } from "next/server";

import { FarmOut } from "@/lib/api-schemas";
import { BackendCallError, callBackend } from "@/lib/backend-client";
import { getOrRefreshAccessToken } from "@/lib/session";

export async function POST(request: Request) {
  const token = await getOrRefreshAccessToken();
  if (!token) {
    return NextResponse.json(
      { code: "authentication_error", message: "Not signed in." },
      { status: 401 },
    );
  }

  let body: unknown;
  try {
    body = await request.json();
  } catch {
    return NextResponse.json(
      { code: "validation_error", message: "Malformed request body." },
      { status: 400 },
    );
  }

  try {
    const backendResponse = await callBackend<unknown>("/api/v1/farms", {
      method: "POST",
      body,
      token,
    });
    const farm = FarmOut.parse(backendResponse);
    return NextResponse.json(farm, { status: 201 });
  } catch (error) {
    if (error instanceof BackendCallError) {
      return NextResponse.json(
        { code: error.code, message: error.message },
        { status: error.status },
      );
    }
    return NextResponse.json(
      { code: "internal_error", message: "Could not create farm." },
      { status: 500 },
    );
  }
}
