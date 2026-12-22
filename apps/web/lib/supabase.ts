import { createServerClient } from "@supabase/ssr";
import { cookies } from "next/headers";

export function config() {
  const url = process.env.NEXT_PUBLIC_SUPABASE_URL;
  const key = process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY;
  return url && key ? { url, key } : null;
}

export async function supabaseServer() {
  const credentials = config();
  if (!credentials) return null;
  const jar = await cookies();
  return createServerClient(credentials.url, credentials.key, {
    cookieOptions: { httpOnly: true, sameSite: "lax", secure: siteOrigin().startsWith("https:") },
    cookies: {
      getAll: () => jar.getAll(),
      setAll(values) {
        try { for (const { name, value, options } of values) jar.set(name, value, options); }
        catch { /* Read-only layouts have cookie refresh handled by the proxy. */ }
      },
    },
  });
}

export function siteOrigin() {
  return new URL(process.env.SITE_URL || "http://localhost:3000").origin;
}

export const apiOrigin = () => (process.env.API_URL || "http://127.0.0.1:8000").replace(/\/$/, "");

export function safeNext(raw: string | null, fallback = "/workspace") {
  return raw && /^\/(?:workspace(?:\/[^?#\\]*)?|onboarding|reset-password)$/.test(raw)
    ? raw : fallback;
}
