import type { MetadataRoute } from "next";
import { siteOrigin } from "@/lib/supabase";

export default function sitemap(): MetadataRoute.Sitemap {
  return ["", "/features", "/how-it-works", "/about", "/privacy", "/terms", "/support", "/demo"]
    .map((path) => ({ url: siteOrigin() + path, changeFrequency: path ? "monthly" : "weekly" }));
}
