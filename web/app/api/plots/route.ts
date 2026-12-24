// Plots API proxy. The browser posts a plot here; we forward it to FastAPI
// with the auth cookie's JWT attached.

import { NextResponse } from "next/server";

import { PlotCreate, PlotOut } from "@/lib/api-schemas";
import { BackendCallError, callBackend } from "@/lib/backend-client";
import { getAccessToken } from "@/lib/session";

export async function POST(request: Request) {
  const token = await getAccessToken();
  if (!token) {
    return NextResponse.json(
      { code: "authentication_error", message: "Not signed in." },
      { status: 401 },
    );
  }

  const parsed = PlotCreate.safeParse(await request.json().catch(() => null));
  if (!parsed.success) {
    return NextResponse.json(
      { code: "validation_error", message: parsed.error.issues[0].message },
      { status: 400 },
    );
  }

  try {
    const plot = PlotOut.parse(
      await callBackend<unknown>("/api/v1/plots", {
        method: "POST",
        body: parsed.data,
        token,
      }),
    );
    return NextResponse.json(plot, { status: 201 });
  } catch (error) {
    if (error instanceof BackendCallError) {
      return NextResponse.json(
        { code: error.code, message: error.message },
        { status: error.status },
      );
    }
    return NextResponse.json(
      { code: "internal_error", message: "Could not save the plot." },
      { status: 500 },
    );
  }
}
