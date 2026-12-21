import { type NextRequest, NextResponse } from "next/server";
import { backendHeaders, backendUrl, isAllowedPath } from "@/lib/backend";

type Ctx = { params: Promise<{ path: string[] }> };

async function forward(req: NextRequest, ctx: Ctx, method: "GET" | "POST") {
  const { path } = await ctx.params;
  const joined = path.join("/");
  if (!isAllowedPath(joined)) {
    return NextResponse.json({ detail: "Not found" }, { status: 404 });
  }

  const wantsDownload = req.nextUrl.searchParams.get("download") === "true";
  const search = wantsDownload && joined.endsWith("/pdf") ? "?download=true" : "";

  const headers = backendHeaders();
  let body: string | undefined;
  if (method === "POST") {
    body = await req.text();
    headers.set("Content-Type", "application/json");
  }

  try {
    const upstream = await fetch(backendUrl(joined, search), {
      method,
      headers,
      body,
      cache: "no-store",
      // Short limits keep each call quick, so a sleeping backend can't hang the page.
      signal: AbortSignal.timeout(joined === "health" ? 8000 : 20000),
    });
    const out = new Headers();
    for (const name of ["content-type", "content-disposition"]) {
      const value = upstream.headers.get(name);
      if (value) out.set(name, value);
    }
    out.set("Cache-Control", "no-store");
    return new Response(upstream.body, { status: upstream.status, headers: out });
  } catch {
    return NextResponse.json({ detail: "Backend unavailable" }, { status: 503 });
  }
}

export async function GET(req: NextRequest, ctx: Ctx) {
  return forward(req, ctx, "GET");
}

export async function POST(req: NextRequest, ctx: Ctx) {
  return forward(req, ctx, "POST");
}