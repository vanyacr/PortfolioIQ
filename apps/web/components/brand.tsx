import Link from "next/link";

export function Brand({ href = "/", compact = false }: { href?: string; compact?: boolean }) {
  return <Link href={href} className="brand" aria-label="PortfolioIQ home">
    <svg width="35" height="35" viewBox="0 0 64 64" aria-hidden="true">
      <rect x="1" y="1" width="62" height="62" rx="17" fill="#D8E8DC" />
      <path d="M17 43V32m10 11V24m10 19V28m10 15V17" stroke="#2D5A3C" strokeWidth="5" strokeLinecap="round" />
      <path d="m17 24 10-8 10 4 10-9" fill="none" stroke="#2D5A3C" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" opacity=".6" />
    </svg>
    {!compact && <span>Portfolio<span className="brand-iq">IQ</span></span>}
  </Link>;
}
