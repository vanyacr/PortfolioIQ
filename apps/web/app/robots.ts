import type { MetadataRoute } from "next";
import { siteOrigin } from "@/lib/supabase";

export default function robots(): MetadataRoute.Robots {
  return { rules: [{ userAgent: "*", allow: "/", disallow: ["/workspace", "/onboarding", "/api", "/auth", "/reset-password"] }],
    sitemap: `${siteOrigin()}/sitemap.xml` };
}
