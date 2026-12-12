// Small wrapper around fetch for the KicksLedger API.
// Pages are served by the same FastAPI app, so paths are relative and no CORS is needed.

export class ApiError extends Error {
  constructor(status, detail) {
    super(typeof detail === "string" ? detail : `Request failed (${status})`);
    this.status = status;
    this.detail = detail;
  }
}

export async function api(method, path, body) {
  const options = { method, headers: { Accept: "application/json" } };
  if (body !== undefined) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }
  const response = await fetch(path, options);
  const data = response.headers.get("content-type")?.includes("json")
    ? await response.json()
    : null;
  // Session missing or expired: go to the login page, then come back here
  if (response.status === 401 && path !== "/auth/login" && !location.pathname.startsWith("/login")) {
    location.replace(`/login.html?next=${encodeURIComponent(location.pathname + location.search)}`);
  }
  if (!response.ok) throw new ApiError(response.status, data?.detail ?? response.statusText);
  return data;
}
