import type { NextConfig } from "next";

const development = process.env.NODE_ENV !== "production";
const supabase = process.env.NEXT_PUBLIC_SUPABASE_URL
  ? new URL(process.env.NEXT_PUBLIC_SUPABASE_URL).origin : "";
if (process.env.PORTFOLIOIQ_ENV === "production") {
  for (const name of ["SITE_URL", "API_URL", "NEXT_PUBLIC_SUPABASE_URL"]) {
    const raw = process.env[name];
    const url = raw ? new URL(raw) : null;
    if (!url || url.protocol !== "https:" || raw !== url.origin ||
        ["localhost", "127.0.0.1", "[::1]"].includes(url.hostname)) {
      throw new Error(`Set ${name} to its exact public HTTPS origin.`);
    }
  }
  if (!process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY || (process.env.RECOVERY_COOKIE_SECRET?.length ?? 0) < 32) {
    throw new Error("Production requires a Supabase publishable key and a server-only recovery cookie secret.");
  }
}
const csp = [
  "default-src 'self'", "object-src 'none'", "base-uri 'self'", "frame-ancestors 'none'",
  `script-src 'self' 'unsafe-inline'${development ? " 'unsafe-eval'" : ""}`,
  "style-src 'self' 'unsafe-inline'", "img-src 'self' data: blob:", "font-src 'self'",
  `connect-src 'self' ${supabase}`, "form-action 'self'", "worker-src 'self'",
].join("; ");

const config: NextConfig = {
  agentRules: false,
  experimental: { agentUpgrade: false },
  logging: { serverFunctions: false, incomingRequests: { ignore: [/\/auth\/callback/] } },
  poweredByHeader: false,
  async headers() {
    return [{ source: "/:path*", headers: [
      { key: "Content-Security-Policy", value: csp },
      { key: "X-Content-Type-Options", value: "nosniff" },
      { key: "X-Frame-Options", value: "DENY" },
      { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
      { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
    ] }];
  },
};
export default config;
