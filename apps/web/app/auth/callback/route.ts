import { NextRequest, NextResponse } from "next/server";
import { cookies } from "next/headers";
import { safeNext, siteOrigin, supabaseServer } from "@/lib/supabase";
import { recoveryCookie, recoveryLifetime, recoveryProof } from "@/lib/recovery";

export async function GET(request: NextRequest) {
  const params = request.nextUrl.searchParams;
  const supabase = await supabaseServer();
  const code = params.get("code");
  const token = params.get("token_hash");
  const type = params.get("type");
  const origin = siteOrigin();
  const headers = { "Cache-Control": "private, no-store", "Referrer-Policy": "no-referrer" };
  if (!supabase) return NextResponse.redirect(new URL("/sign-in?error=setup", origin), { headers });
  const otp = token && (type === "email" || type === "recovery" || type === "signup");
  const result = otp
    ? await supabase.auth.verifyOtp({ token_hash: token, type })
    : code ? await supabase.auth.exchangeCodeForSession(code) : null;
  if (!result || result.error || !result.data.session) {
    return NextResponse.redirect(new URL("/sign-in?error=callback", origin), { headers });
  }
  const recovery = (otp && type === "recovery") ||
    ("redirectType" in result.data && result.data.redirectType === "recovery");
  const next = safeNext(params.get("next"));
  const jar = await cookies();
  if (recovery) {
    const proof = recoveryProof(result.data.session.access_token);
    if (!proof) {
      await supabase.auth.signOut({ scope: "local" });
      return NextResponse.redirect(new URL("/sign-in?error=setup", origin), { headers });
    }
    jar.set(recoveryCookie, proof, {
      httpOnly: true, sameSite: "lax", secure: origin.startsWith("https:"), path: "/", maxAge: recoveryLifetime,
    });
    return NextResponse.redirect(new URL("/reset-password", origin), { headers });
  }
  jar.delete(recoveryCookie);
  return NextResponse.redirect(new URL(next === "/reset-password" ? "/workspace" : next, origin), { headers });
}
