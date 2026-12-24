// Shared by the routes that add, change and divide a plot: checks what the
// browser sent and forwards it to FastAPI with the auth cookie's JWT attached.

import { NextResponse } from "next/server";
import { z } from "zod";

import { PlotInput, PlotOut } from "./api-schemas";
import { BackendCallError, callBackend } from "./backend-client";
import { getOrRefreshAccessToken } from "./session";

export async function savePlot(
  request: Request,
  method: "POST" | "PATCH",
  path: string,
) {
  return forward(request, method, path, { input: PlotInput, output: PlotOut });
}

/** Leave out `input` for a request that has no body. */
export async function forward(
  request: Request,
  method: "POST" | "PATCH" | "DELETE",
  path: string,
  { input, output }: { input?: z.ZodType; output: z.ZodType },
) {
  const token = await getOrRefreshAccessToken();
  if (!token) {
    return NextResponse.json(
      { code: "authentication_error", message: "Not signed in." },
      { status: 401 },
    );
  }

  const parsed = input?.safeParse(await request.json().catch(() => null));
  if (parsed && !parsed.success) {
    return NextResponse.json(
      { code: "validation_error", message: parsed.error.issues[0].message },
      { status: 400 },
    );
  }

  try {
    const saved = output.parse(
      await callBackend<unknown>(path, { method, body: parsed?.data, token }),
    );
    return NextResponse.json(saved, { status: method === "POST" ? 201 : 200 });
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
