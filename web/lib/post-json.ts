// For forms in the browser: posts to one of our API routes. Returns null when
// it worked, otherwise a message to show.

export async function postJson(
  path: string,
  body: unknown,
): Promise<string | null> {
  try {
    const response = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (response.ok) return null;
    const payload = await response.json().catch(() => ({}));
    return payload.message ?? "Something went wrong. Try again.";
  } catch {
    return "Could not reach the server. Check your connection.";
  }
}

/** The token from an emailed link, which carries it after the "#". */
export function tokenFromLink(): string | null {
  return new URLSearchParams(window.location.hash.slice(1)).get("token");
}
