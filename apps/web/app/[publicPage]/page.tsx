import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { AuthForm, type AuthMode } from "@/components/auth-form";
import { Features, Footer, PublicHeader, Steps, faq } from "@/components/marketing";
import { config } from "@/lib/supabase";

const pages = {
  features: "Features", "how-it-works": "How it works", about: "About PortfolioIQ",
  privacy: "Privacy policy", terms: "Terms of use", support: "Support",
  "sign-in": "Sign in", "sign-up": "Create an account", "forgot-password": "Forgot password", "reset-password": "Reset password",
};
const authPages = new Set(["sign-in", "sign-up", "forgot-password", "reset-password"]);
type PageProps = {
  params: Promise<{ publicPage: string }>;
  searchParams: Promise<{ error?: string; notice?: string }>;
};

export async function generateMetadata({ params }: PageProps): Promise<Metadata> {
  const slug = (await params).publicPage;
  return { title: pages[slug as keyof typeof pages] || "Page not found", robots: authPages.has(slug) ? { index: false } : undefined };
}

export default async function PublicPage({ params, searchParams }: PageProps) {
  const slug = (await params).publicPage;
  if (!Object.hasOwn(pages, slug)) notFound();
  if (authPages.has(slug)) {
    const { error, notice } = await searchParams;
    return <AuthForm mode={slug as AuthMode} configured={!!config()}
      google={process.env.NEXT_PUBLIC_GOOGLE_OAUTH === "true"} flash={error || notice} />;
  }
  return <><PublicHeader /><main id="main" className="page-width article">
    <h1>{pages[slug as keyof typeof pages]}</h1>
    {slug === "features" && <><p>Bring portfolios, trades, dated prices and import history into one workspace.</p><Features /></>}
    {slug === "how-it-works" && <><p>PortfolioIQ accepts INR trades and uses dated closes for valuations.</p><Steps />
      <h2>CSV requirements</h2><p>Map the owner, ticker, company, sector, side, quantity, price, currency and trade date. The generic mapper accepts an optional external transaction ID and fees.</p>
      <Link className="text-link" href="/api/data/samples/generic">Download the generic CSV template</Link></>}
    {slug === "about" && <><p>PortfolioIQ brings investment records together across personal accounts and family portfolios. It makes the numbers traceable from individual trades to a portfolio view.</p>
      <p>The public demo uses fictional owners, trades and dated prices. Production valuations depend on the reference prices you provide.</p><Link href="/demo" className="text-link">Explore the demo</Link></>}
    {slug === "privacy" && <><p>PortfolioIQ processes your account email, profile, portfolio labels, trades, import results and dated reference prices. Supabase handles account credentials and stores private workspace data.</p>
      <h2>CSV processing and access</h2><p>Uploads are processed in memory or temporary request storage. Accepted fields, file names, checksums and validation findings are retained for lineage. Original CSV documents and raw rejected rows are not archived by the application.</p>
      <h2>Account deletion</h2><p>Use Settings to request deletion after password verification. Account deletion removes the account and linked portfolio data from the active database. Backup retention depends on the deployment.</p>
      <h2>Information to confirm before public launch</h2><p>The operator must publish their identity, contact address, hosting regions, retention and backup policies, and any jurisdiction-specific rights and disclosures before accepting public registrations.</p></>}
    {slug === "terms" && <><p>PortfolioIQ is a recordkeeping and descriptive analytics tool. You are responsible for the accuracy of imported transactions and reference prices and for your investment decisions.</p>
      <h2>Valuations and scope</h2><p>Price dates, quality findings and coverage are shown with reports. Weighted-average results are for descriptive portfolio analysis. The app does not execute trades or provide investment advice or tax calculations.</p>
      <h2>Information to confirm before public launch</h2><p>The operator must publish their legal identity and contact address, review use restrictions and liability language, and specify applicable terms and dispute procedures before public launch.</p></>}
    {slug === "support" && <><p>Check the answers below or see the <Link href="/how-it-works" className="text-link">CSV import guide</Link>.</p>
      {faq.map(([question, answer]) => <section key={question}><h2>{question}</h2><p>{answer}</p></section>)}
      <h2>Account access</h2><p><Link className="text-link" href="/forgot-password">Request an email reset link</Link> if you cannot sign in.</p>
      {process.env.SUPPORT_EMAIL && <a className="text-link" href={`mailto:${process.env.SUPPORT_EMAIL}`}>Email support</a>}</>}
  </main><Footer /></>;
}
