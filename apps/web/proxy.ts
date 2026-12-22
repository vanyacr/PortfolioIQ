import { createServerClient } from "@supabase/ssr";
import { NextResponse, type NextRequest } from "next/server";
import { config as supabaseConfig, siteOrigin } from "@/lib/supabase";

export async function proxy(request: NextRequest) {
  let response = NextResponse.next({ request });
  const credentials = supabaseConfig();
  if (!credentials) return NextResponse.redirect(new URL("/sign-in?error=setup", request.url));
  const supabase = createServerClient(credentials.url, credentials.key, {
    cookieOptions: { httpOnly: true, sameSite: "lax", secure: siteOrigin().startsWith("https:") },
    cookies: {
      getAll: () => request.cookies.getAll(),
      setAll(values) {
        for (const { name, value } of values) request.cookies.set(name, value);
        response = NextResponse.next({ request });
        for (const { name, value, options } of values) response.cookies.set(name, value, options);
      },
    },
  });
  const { data, error } = await supabase.auth.getClaims();
  if (error || !data?.claims?.sub) return NextResponse.redirect(new URL("/sign-in", request.url));
  response.headers.set("Cache-Control", "private, no-store");
  return response;
}

export const config = { matcher: ["/workspace/:path*", "/onboarding"] };
