"use client";

import Link from "next/link";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ArrowDownToLine, ArrowRight, FileUp, Plus, Printer } from "lucide-react";
import { signOut } from "@/app/auth/actions";
import { api, dateLabel, jsonRequest, money, today, type Profile, type Workspace } from "@/lib/data";
import { Help, Imports, QualityCenter, ReferencePrices, Transactions } from "./data-views";
import { Analytics, Card, FilterBar, Historical, Holdings, Overview, Portfolios } from "./portfolio-views";
import { Button, ErrorNotice, Modal, Skeleton } from "./ui";
import { useWorkspace } from "./workspace-context";

export const pageTitles = {
  overview: ["Portfolio overview", "A consolidated view of your investments, cost and performance."],
  portfolios: ["Portfolios", "Manage personal, family and brokerage account portfolios."],
  holdings: ["Holdings", "Review open positions, dated reference prices and allocation."],
  transactions: ["Transactions", "Search, add and trace the trades that shape your portfolio."],
  imports: ["Data imports", "Bring CSV transactions into your workspace with a validation preview."],
  quality: ["Data quality", "Review import outcomes, freshness and source lineage."],
  analytics: ["Analytics", "Explore how your investments are spread across portfolios, owners and sources."],
  history: ["Historical trends", "Reconstruct past values and review dated portfolio snapshots."],
  reports: ["Reports", "Download your portfolio data or print a portfolio summary."],
  settings: ["Settings", "Manage your account profile and workspace preferences."],
  help: ["Help", "Get help with CSV formatting, valuation and account access."],
} as const;
export type WorkspacePageKey = keyof typeof pageTitles;

const reportItems = [
  ["holdings", "Consolidated holdings"], ["transactions", "Transactions"], ["summary", "Portfolio summary"],
  ["owners", "Owner analytics"], ["quality", "Data quality"], ["snapshots", "Historical snapshots"], ["rejected", "Rejected records"],
];

function Reports({ data }: { data: Workspace }) {
  const { demo, scope } = useWorkspace();
  const rows = [
    ["Gross purchases", money(data.metrics.gross_purchases)], ["Open cost basis", money(data.metrics.cost_basis)],
    ["Reference value", money(data.metrics.market_value)], ["Realized profit/loss", money(data.metrics.realized_pl)],
    ["Unrealized profit/loss", money(data.metrics.unrealized_pl)],
  ];
  return <>
    <div className="no-print"><Card title="CSV downloads" subtitle="Exports include generation time. Portfolio analytics use the selected valuation date.">
      <ul className="list-rows">{reportItems.map(([slug, title]) => <li key={slug}><b>{title}</b><Button asChild variant="secondary">
        <a href={`/api/data${demo ? "/demo" : ""}/reports/${slug}${scope}`} aria-label={`Download ${title}`}><ArrowDownToLine size={16}/> CSV</a></Button></li>)}</ul>
    </Card></div>
    <section className="surface print-sheet">
      <div className="card-heading"><div><p className="eyebrow">PORTFOLIOIQ</p><h2>Portfolio summary</h2>
        <p>Generated {dateLabel(today())} · Valuation date {dateLabel(data.as_of)} · INR{demo && " · Synthetic demo"}</p></div>
        <Button className="no-print" variant="secondary" onClick={() => window.print()}><Printer size={16}/> Print / save PDF</Button></div>
      <table className="data-table"><thead><tr><th scope="col">Metric</th><th scope="col">Value</th></tr></thead>
        <tbody>{rows.map(([label, value]) => <tr key={label}><td>{label}</td><td>{value}</td></tr>)}</tbody></table>
      <p className="data-note">Gross purchases exclude fees. Remaining cost includes buy fees. Realized P/L subtracts sell fees and removed average cost. Reference value and unrealized P/L require full dated price coverage.</p>
    </section>
  </>;
}

function Settings() {
  const { demo, refresh, setPractice, update } = useWorkspace();
  const [error, setError] = useState<unknown>();
  const [profileError, setProfileError] = useState<unknown>();
  const [deleting, setDeleting] = useState(false);
  const [busy, setBusy] = useState(false);
  const profile = useQuery({ enabled: !demo, queryKey: ["private", "profile"], queryFn: () => api<Profile>("/profile") });
  if (demo) return <Card title="Demo session" subtitle="This session uses fictional portfolios and synthetic prices.">
    <Button variant="secondary" onClick={() => {
      setPractice([]);
      for (const key of ["portfolio_id", "owner", "source", "sector", "start", "as_of"] as const) update(key, "");
      void refresh("Demo reset.");
    }}>Reset demo</Button>
  </Card>;
  return <>
    <Card title="Profile">
      {profile.isPending ? <Skeleton/> : profile.error ? <ErrorNotice error={profile.error}/> :
        <form className="form-grid" onSubmit={async (event) => {
          event.preventDefault(); setBusy(true); setProfileError(undefined);
          const values = Object.fromEntries(new FormData(event.currentTarget));
          try { await api("/profile", jsonRequest("PATCH", { ...values, currency: "INR", market: "India" })); await refresh("Profile saved."); }
          catch (error) { setProfileError(error); } finally { setBusy(false); }
        }}>
          <label className="field">Display name<input name="display_name" maxLength={80} required defaultValue={profile.data?.display_name}/></label>
          <label className="field">Portfolio purpose<select name="purpose" defaultValue={profile.data?.purpose || "personal"}>
            <option value="personal">Personal investments</option><option value="family">Family investments</option>
            <option value="multiple">Multiple accounts</option></select></label>
          <p className="muted form-full">Currency · INR. Market · India.</p>
          <div className="form-full"><ErrorNotice error={profileError}/></div><Button disabled={busy} type="submit">Save profile</Button>
        </form>}
    </Card>
    <Card title="Security and account" subtitle="Reset your password, sign out, or permanently delete your PortfolioIQ data.">
      <div className="button-row">
        <Button variant="secondary" asChild><Link href="/forgot-password">Reset password</Link></Button>
        <form action={signOut}><Button variant="ghost" type="submit">Sign out</Button></form>
        <Button variant="danger" onClick={() => { setError(undefined); setDeleting(true); }}>Delete account</Button>
      </div>
    </Card>
    <Modal open={deleting} onOpenChange={setDeleting} title="Permanently delete your account?"
      description="This removes your account and linked portfolios, trades, prices and audit records. Export any records you want to keep.">
      <form className="form-stack" onSubmit={async (event) => {
        event.preventDefault(); setBusy(true); setError(undefined);
        const values = Object.fromEntries(new FormData(event.currentTarget));
        try { await api("/account/delete", jsonRequest("POST", values)); await signOut(); }
        catch (error) { setError(error); } finally { setBusy(false); }
      }}>
        <label className="field">Current password<input name="password" type="password" autoComplete="current-password" required maxLength={128}/></label>
        <label className="field">Type DELETE to confirm<input name="confirmation" required pattern="DELETE" autoComplete="off"/></label>
        <ErrorNotice error={error}/><div className="button-row"><Button variant="danger" type="submit" disabled={busy}>Delete my account</Button>
          <Button variant="ghost" type="button" onClick={() => setDeleting(false)}>Cancel</Button></div>
      </form>
    </Modal>
  </>;
}

export function WorkspacePage({ page }: { page: WorkspacePageKey }) {
  const { query, demo, root, update } = useWorkspace();
  const [title, subtitle] = pageTitles[page];
  const data = query.data;
  const filters = ["overview", "holdings", "analytics", "history", "reports"].includes(page);
  return <>
    <div className="workspace-heading no-print">
      <div>{demo && <span className="demo-marker">Synthetic demo</span>}<h1>{title}</h1><p>{subtitle}</p></div>
      {page === "overview" && <div className="button-row"><Button asChild variant="secondary">
        <Link href={`${root}/imports`}><FileUp size={16}/> {demo ? "Practice import" : "Import CSV"}</Link></Button>
        {!demo && <Button asChild><Link href={`${root}/transactions?add=1`}><Plus size={17}/> New transaction</Link></Button>}</div>}
    </div>
    {page === "help" ? <Help/> : page === "settings" ? <Settings/> :
      query.isPending ? <Skeleton/> : query.error ? <div className="surface form-stack">
        <ErrorNotice error={query.error}/><Button variant="secondary" onClick={() => query.refetch()}>Retry loading</Button>
        <Button variant="ghost" onClick={() => { update("start", ""); update("as_of", ""); }}>Reset date filters</Button>
        {!demo && <Link href="/demo" className="text-link">Explore the synthetic demo <ArrowRight size={15}/></Link>}
      </div> : data && <>
        {filters && <FilterBar data={data}/>}
        {page === "overview" && <Overview data={data}/>}
        {page === "portfolios" && <Portfolios data={data}/>}
        {page === "holdings" && <><Holdings data={data}/><ReferencePrices/></>}
        {page === "transactions" && <Transactions data={data}/>}
        {page === "imports" && <Imports data={data}/>}
        {page === "quality" && <QualityCenter/>}
        {page === "analytics" && <Analytics data={data}/>}
        {page === "history" && <Historical data={data}/>}
        {page === "reports" && <Reports data={data}/>}
      </>}
  </>;
}
