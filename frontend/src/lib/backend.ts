const BACKEND_URL = process.env.BACKEND_URL ?? "http://127.0.0.1:8000";
const API_KEY = process.env.APP_API_KEY ?? "";

// Only these backend paths can be reached through the proxy.
const ALLOWED = [
  /^health$/,
  /^jobs$/,
  /^jobs\/[0-9a-f]{32}$/,
  /^jobs\/[0-9a-f]{32}\/(markdown|pdf|approve)$/,
];

export function isAllowedPath(path: string): boolean {
  return ALLOWED.some((pattern) => pattern.test(path));
}

export function backendUrl(path: string, search: string): string {
  return `${BACKEND_URL.replace(/\/+$/, "")}/${path}${search}`;
}

export function backendHeaders(): Headers {
  const headers = new Headers();
  if (API_KEY) headers.set("X-API-Key", API_KEY);
  return headers;
}