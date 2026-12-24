// Centralised runtime configuration.
// If a required env var is missing at import time, we crash early rather
// than a mysterious 500 later. Server-side only.

function required(name: string): string {
  const value = process.env[name];
  if (!value) {
    throw new Error(`Missing required environment variable: ${name}`);
  }
  return value;
}

export const config = {
  // Used from Next.js API routes to reach the FastAPI backend.
  backendUrl: required("BACKEND_URL"),
  // Same value as WEB_PROXY_SECRET on the backend. Optional: without it the
  // backend cannot tell visitors apart, and its rate limits are looser.
  webProxySecret: process.env.WEB_PROXY_SECRET ?? "",
} as const;

// Browser-safe values embedded into the client bundle at build time.
// Only NEXT_PUBLIC_* variables are exposed to the browser.
export const publicConfig = {
  backendUrl: process.env.NEXT_PUBLIC_BACKEND_URL ?? "http://127.0.0.1:8000",
} as const;
