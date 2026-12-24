// Thin wrapper around fetch() for talking to the FastAPI backend.
// Server-side only; the browser never talks to the backend directly.
// The browser goes through our Next.js API routes so the auth cookie
// is added server-side.

import { config } from "./config";
import { BackendError } from "./api-schemas";

export class BackendCallError extends Error {
  constructor(
    public readonly status: number,
    public readonly code: string,
    message: string,
  ) {
    super(message);
    this.name = "BackendCallError";
  }
}

interface CallOptions {
  method?: "GET" | "POST" | "PATCH" | "DELETE";
  body?: unknown;
  token?: string;
  /** Passes on this visitor's address, for the backend's rate limits. */
  visitor?: Request;
}

export async function callBackend<T>(
  path: string,
  options: CallOptions = {},
): Promise<T> {
  const url = `${config.backendUrl}${path}`;
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    Accept: "application/json",
  };
  if (options.token) {
    headers.Authorization = `Bearer ${options.token}`;
  }

  if (options.visitor && config.webProxySecret) {
    // Vercel sets this header itself, so a visitor cannot fake it.
    const address = options.visitor.headers.get("x-real-ip");
    if (address) {
      headers["X-Visitor-IP"] = address;
      headers["X-Web-Proxy-Secret"] = config.webProxySecret;
    }
  }

  const response = await fetch(url, {
    method: options.method ?? "GET",
    headers,
    body: options.body ? JSON.stringify(options.body) : undefined,
    // Never cache authenticated calls.
    cache: "no-store",
  });

  if (!response.ok) {
    let code = "unknown_error";
    let message = `Backend returned ${response.status}`;
    try {
      const errorPayload = BackendError.parse(await response.json());
      code = errorPayload.code;
      message = errorPayload.message;
    } catch {
      // Response body empty or malformed — use defaults above.
    }
    throw new BackendCallError(response.status, code, message);
  }

  return response.json() as Promise<T>;
}
