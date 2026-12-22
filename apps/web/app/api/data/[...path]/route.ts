import { NextRequest, NextResponse } from "next/server";
import { apiOrigin, siteOrigin, supabaseServer } from "@/lib/supabase";

type Context = { params: Promise<{ path: string[] }> };
const publicRoots = new Set(["demo", "samples"]);
const privateRoots = new Set(["workspace", "profile", "portfolios", "onboarding", "transactions",
  "imports", "quality", "prices", "snapshots", "reports", "account"]);
const maxBytes = 4.25 * 1024 * 1024;
const noStore = { "Cache-Control": "private, no-store" };

async function forward(request: NextRequest, { params }: Context) {
  const { path } = await params;
  const [root] = path;
  if (!root || !path.every((part) => /^[a-z0-9_-]+$/i.test(part)) ||
      (!publicRoots.has(root) && !privateRoots.has(root))) {
    return NextResponse.json({ detail: "Route could not be found." }, { status: 404, headers: noStore });
  }
  const write = !["GET", "HEAD"].includes(request.method);
  if (write && (publicRoots.has(root) || request.headers.get("origin") !== siteOrigin())) {
    return NextResponse.json({ detail: "This operation requires a same-origin request." }, { status: 403, headers: noStore });
  }
  const headers = new Headers();
  if (!publicRoots.has(root)) {
    const supabase = await supabaseServer();
    if (!supabase) return NextResponse.json({ detail: "Supabase Auth is not configured." }, { status: 503, headers: noStore });
    const verified = await supabase.auth.getClaims();
    if (verified.error || !verified.data?.claims.sub) {
      return NextResponse.json({ detail: "Sign in to access your portfolios." }, { status: 401, headers: noStore });
    }
    const { data } = await supabase.auth.getSession();
    if (!data.session?.access_token) {
      return NextResponse.json({ detail: "Your session expired." }, { status: 401, headers: noStore });
    }
    headers.set("Authorization", `Bearer ${data.session.access_token}`);
  }
  const contentType = request.headers.get("content-type");
  if (contentType) headers.set("Content-Type", contentType);
  try {
    let body: ArrayBuffer | undefined;
    if (write && request.body) {
      const reader = request.body.getReader();
      const chunks: Uint8Array[] = [];
      let size = 0;
      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        size += value.length;
        if (size > maxBytes) {
          await reader.cancel();
          return NextResponse.json({ detail: "Choose a CSV up to 4 MiB." }, { status: 413, headers: noStore });
        }
        chunks.push(value);
      }
      const bytes = new Uint8Array(size);
      let index = 0;
      for (const chunk of chunks) { bytes.set(chunk, index); index += chunk.length; }
      body = bytes.buffer;
    }
    const upstream = await fetch(`${apiOrigin()}/${path.join("/")}${request.nextUrl.search}`, {
      method: request.method, headers, body, cache: "no-store", redirect: "error", signal: AbortSignal.timeout(30000),
    });
    const outputHeaders = new Headers(noStore);
    for (const key of ["Content-Type", "Content-Disposition", "Retry-After"]) {
      const value = upstream.headers.get(key);
      if (value) outputHeaders.set(key, value);
    }
    return new NextResponse(upstream.body, { status: upstream.status, headers: outputHeaders });
  } catch {
    return NextResponse.json({ detail: "PortfolioIQ could not reach the API. Try again shortly." }, { status: 502, headers: noStore });
  }
}

export const GET = forward;
export const POST = forward;
export const PATCH = forward;
export const DELETE = forward;
