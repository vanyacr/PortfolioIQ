import type { MetadataRoute } from "next";

export default function manifest(): MetadataRoute.Manifest {
  return {
    id: "/", name: "PortfolioIQ", short_name: "PortfolioIQ", start_url: "/",
    display: "standalone", background_color: "#FAF9F6", theme_color: "#FAF9F6",
    description: "All your investments. One beautiful view.",
    icons: [
      {src: "/app-icon-192.png", sizes: "192x192", type: "image/png", purpose: "any"},
      {src: "/app-icon-512.png", sizes: "512x512", type: "image/png", purpose: "any"},
    ],
  };
}
