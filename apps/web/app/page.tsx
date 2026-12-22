import Link from "next/link";
import { ArrowRight, ChartNoAxesCombined, ChevronDown, CirclePlay, FileSpreadsheet } from "lucide-react";
import { Features, Footer, PrivacyBlurb, PublicHeader, Steps, faq } from "@/components/marketing";
import { HeroPreview } from "@/components/hero-preview";
import { Button } from "@/components/ui";

export default function Home() {
  return <>
    <PublicHeader />
    <main id="main">
      <section className="landing-hero page-width">
        <div className="hero-copy">
          <p className="eyebrow"><ChartNoAxesCombined size={16} /> A PERSONAL INVESTMENT WORKSPACE</p>
          <h1>All your investments.<br /><em>One beautiful view.</em></h1>
          <p className="hero-lede">Bring brokerage accounts, personal portfolios, and family holdings together. See what you own, where your money is, and how it changes over time.</p>
          <div className="button-row">
            <Button asChild><Link href="/sign-up">Get started <ArrowRight size={17} /></Link></Button>
            <Button asChild variant="secondary"><Link href="/demo"><CirclePlay size={17} /> Explore demo</Link></Button>
          </div>
          <p className="hero-note">CSV imports <span>·</span> Dated valuations <span>·</span> Private portfolios</p>
        </div>
        <HeroPreview />
      </section>
      <div className="landing-format-strip">
        <div className="page-width"><span><FileSpreadsheet size={20} /> Import from a CSV</span><span>Generic column mapping</span>
          <span>Cedar · Harbor · Meridian · Quartz sample formats</span></div>
      </div>
      <section className="page-width landing-section">
        <p className="eyebrow">YOUR PORTFOLIO, IN FOCUS</p><h2>Know what you own.</h2>
        <p className="section-lede">From the first CSV import to a consolidated view of your holdings, the details stay connected.</p>
        <Features />
      </section>
      <section className="page-width landing-section how-section">
        <p className="eyebrow">GETTING STARTED</p><h2>From trades to a clear picture.</h2><Steps />
      </section>
      <section className="page-width landing-section"><PrivacyBlurb /></section>
      <section className="page-width landing-section faq-layout">
        <div><p className="eyebrow">BEFORE YOU START</p><h2>Common questions</h2><Link href="/support" className="text-link">Visit support <ArrowRight size={16} /></Link></div>
        <div>{faq.map(([question, answer]) => <details className="faq" key={question}><summary>{question}<ChevronDown size={18} /></summary><p>{answer}</p></details>)}</div>
      </section>
      <section className="page-width landing-cta"><h2>Your investments, beautifully connected.</h2>
        <Button asChild><Link href="/sign-up">Create an account <ArrowRight size={17} /></Link></Button></section>
    </main>
    <Footer />
  </>;
}
