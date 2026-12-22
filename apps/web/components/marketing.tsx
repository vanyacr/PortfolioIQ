import Link from "next/link";
import { ArrowDownToLine, ArrowRight, ChartNoAxesCombined, Files, Fingerprint, Layers3, Menu, ShieldCheck, UsersRound } from "lucide-react";
import { Brand } from "./brand";
import { Button } from "./ui";

export const links = [
  ["Features", "/features"], ["How it works", "/how-it-works"], ["About", "/about"],
] as const;

export function PublicHeader() {
  return <header className="public-header">
    <div className="public-nav">
      <Brand />
      <nav aria-label="Main navigation" className="marketing-nav">{links.map(([label, path]) => <Link href={path} key={path}>{label}</Link>)}</nav>
      <div className="nav-actions"><Link href="/sign-in">Sign in</Link><Button asChild><Link href="/sign-up">Get started <ArrowRight size={16} /></Link></Button></div>
      <details className="mobile-public"><summary aria-label="Open navigation"><Menu /></summary>
        <nav aria-label="Mobile navigation">{[...links, ["Sign in", "/sign-in"], ["Get started", "/sign-up"]].map(([label, path]) => <Link href={path} key={path}>{label}</Link>)}</nav>
      </details>
    </div>
  </header>;
}

export function Footer() {
  return <footer className="public-footer page-width">
    <div><Brand /><p>Your investments, beautifully connected.</p></div>
    <nav aria-label="Footer">{[["Features", "/features"], ["How it works", "/how-it-works"], ["About", "/about"],
      ["Privacy", "/privacy"], ["Terms", "/terms"], ["Support", "/support"]].map(([label, path]) =>
      <Link key={path} href={path}>{label}</Link>)}</nav>
  </footer>;
}

export const featureCards = [
  { icon: Layers3, color: "sage", title: "One place for every portfolio", text: "Keep personal accounts and family portfolios separate, then see how they add up." },
  { icon: Files, color: "lavender", title: "Bring your own CSV", text: "Map columns, review validation and confirm what goes into your portfolio." },
  { icon: ChartNoAxesCombined, color: "blue", title: "See what changed", text: "Follow investment activity, remaining cost and historical value with dated reference prices." },
  { icon: UsersRound, color: "peach", title: "Understand each owner’s holdings", text: "Organize positions by owner or account, and compare their exposure side by side." },
  { icon: Fingerprint, color: "butter", title: "Follow every import", text: "See why any row was rejected and trace accepted trades back to the import run and source line." },
  { icon: ArrowDownToLine, color: "sage", title: "Take your reports with you", text: "Export transactions, holdings, snapshots and quality reports, or print a portfolio summary." },
];

export function Features() {
  return <div className="feature-grid">{featureCards.map(({ icon: Icon, color, title, text }) =>
    <article key={title} className="surface feature-card"><span className={`icon-tile tint-${color}`}><Icon size={22} /></span>
      <h3>{title}</h3><p>{text}</p></article>)}</div>;
}

export function Steps() {
  return <ol className="step-grid">
    <li><b>01</b><h3>Create a portfolio</h3><p>Name it and choose how you want to organize your accounts.</p></li>
    <li><b>02</b><h3>Bring in your trades</h3><p>Upload a CSV, map the fields and review the accepted and rejected rows.</p></li>
    <li><b>03</b><h3>Explore the full picture</h3><p>Add dated prices to see what your portfolio is worth and review its historical allocation.</p></li>
  </ol>;
}

export function PrivacyBlurb() {
  return <div className="privacy-strip">
    <span className="icon-tile tint-sage"><ShieldCheck /></span>
    <div><h2>Built for private portfolios</h2><p>Real workspaces require sign-in. Each account can access its own portfolios. CSV files are processed without collecting brokerage passwords.</p></div>
    <Link href="/privacy" className="text-link">Read our privacy policy <ArrowRight size={16} /></Link>
  </div>;
}

export const faq = [
  ["Which investments are supported?", "The initial release supports INR equity buys and sells. You can organize holdings by portfolio, owner and source."],
  ["Can I use my own broker export?", "Yes. Use the generic mapper to assign required transaction fields. The four example adapters use fictional brokers and sample files."],
  ["Where do portfolio values come from?", "PortfolioIQ uses dated reference prices you enter or import. The public demo has its own synthetic prices."],
  ["Can I explore without an account?", "Yes. The public demo includes fictional owners and portfolios. It runs separately from private workspaces."],
];
