import type { Metadata, Viewport } from "next";
import "@fontsource-variable/inter";
import "./globals.css";
import { Providers } from "@/components/providers";
import { siteOrigin } from "@/lib/supabase";

export const metadata: Metadata = {
  metadataBase: new URL(siteOrigin()),
  title: { default: "PortfolioIQ — Your investments, beautifully connected", template: "%s | PortfolioIQ" },
  description: "Bring your investment accounts, portfolios, and family holdings together in one thoughtful dashboard.",
  applicationName: "PortfolioIQ",
  openGraph: { title: "PortfolioIQ", description: "All your investments. One beautiful view.", type: "website" },
  appleWebApp: { capable: true, title: "PortfolioIQ", statusBarStyle: "default" },
};

export const viewport: Viewport = { themeColor: "#FAF9F6", colorScheme: "light" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return <html lang="en"><body><a href="#main" className="skip-link">Skip to content</a><Providers>{children}</Providers></body></html>;
}
