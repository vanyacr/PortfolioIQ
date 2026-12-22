"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { motion, useReducedMotion } from "motion/react";
import * as Menu from "@radix-ui/react-dropdown-menu";
import {
  ArrowUpRight, BarChart3, CircleHelp, ClipboardCheck, Clock3, FileDown, FileUp, LayoutDashboard, List,
  LogOut, Menu as MenuIcon, PanelLeft, Search, Settings, Wallet, ChartPie,
} from "lucide-react";
import { api, queryString, type Trade } from "@/lib/data";
import { signOut } from "@/app/auth/actions";
import { Brand } from "./brand";
import { Button, Modal } from "./ui";
import { useWorkspace } from "./workspace-context";

export const sections = [
  ["Overview", "", LayoutDashboard], ["Portfolios", "portfolios", Wallet], ["Holdings", "holdings", ChartPie],
  ["Transactions", "transactions", List], ["Data Imports", "imports", FileUp], ["Data Quality", "quality", ClipboardCheck],
  ["Analytics", "analytics", BarChart3], ["Historical Trends", "history", Clock3], ["Reports", "reports", FileDown],
  ["Settings", "settings", Settings], ["Help", "help", CircleHelp],
] as const;

export function WorkspaceShell({ children, displayName }: { children: ReactNode; displayName: string }) {
  const { demo, root, filters, update, query, practice } = useWorkspace();
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [palette, setPalette] = useState(false);
  const [term, setTerm] = useState("");
  const path = usePathname();
  const reducedMotion = useReducedMotion();
  const active = sections.find(([, slug]) => path === (slug ? `${root}/${slug}` : root)) || sections[0];
  const search = useQuery({
    queryKey: [demo ? "demo" : "private", "search", filters.portfolio_id, term, practice.join(",")],
    enabled: palette && term.trim().length >= 2,
    queryFn: () => api<{ rows: Trade[] }>((demo ? "/demo/transactions" : "/transactions") + queryString({
      search: term.trim(), limit: 6, portfolio_id: filters.portfolio_id, practice: demo ? practice.join(",") : undefined,
    })),
  });
  const closeMobile = () => setMobileOpen(false);
  useEffect(() => {
    function key(event: KeyboardEvent) {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setPalette((open) => !open);
      }
      if (event.key === "Escape") setMobileOpen(false);
    }
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, []);
  const initials = displayName.split(/\s+/).slice(0, 2).map((word) => word[0]).join("").toUpperCase() || "PI";
  return <div className={`workspace-shell ${collapsed ? "collapsed" : ""}`}>
    {mobileOpen && <button className="nav-scrim" onClick={closeMobile} aria-label="Close navigation" />}
    <aside id="workspace-navigation" className={`sidebar ${mobileOpen ? "open" : ""}`} aria-label="Workspace sidebar">
      <Brand href={root} compact={collapsed && !mobileOpen} />
      <label className="workspace-switch field" title="Change portfolio">Portfolio
        <select value={filters.portfolio_id} onChange={(event) => { update("portfolio_id", event.target.value); closeMobile(); }}>
          <option value="">All portfolios</option>
          {query.data?.portfolios.map((portfolio) => <option key={portfolio.id} value={portfolio.id}>
            {portfolio.name}{portfolio.archived_at ? " (archived)" : ""}</option>)}
        </select>
      </label>
      <nav aria-label="Workspace navigation" className="sidebar-menu">
        <p className="sidebar-caption nav-text">WORKSPACE</p>
        {sections.slice(0, 9).map(([label, slug, Icon]) => <Link key={label}
          href={slug ? `${root}/${slug}` : root} aria-label={label} title={label}
          aria-current={active[1] === slug ? "page" : undefined} onClick={closeMobile}>
          <Icon size={18}/><span className="nav-text">{label}</span></Link>)}
      </nav>
      <nav aria-label="Workspace support" className="sidebar-bottom">
        {sections.slice(9).map(([label, slug, Icon]) => <Link key={slug} href={`${root}/${slug}`}
          aria-label={label} title={label} aria-current={active[1] === slug ? "page" : undefined} onClick={closeMobile}>
          <Icon size={18}/><span className="nav-text">{label}</span></Link>)}
      </nav>
    </aside>
    <div className="workspace-main">
      <header className="topbar">
        <div className="topbar-left">
          <button className="icon-button desktop-sidebar" aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            onClick={() => setCollapsed(!collapsed)}><PanelLeft size={17}/></button>
          <button className="icon-button mobile-sidebar" aria-label="Open navigation" aria-expanded={mobileOpen} aria-controls="workspace-navigation"
            onClick={() => setMobileOpen(!mobileOpen)}><MenuIcon size={19}/></button>
          <p className="crumb">Workspace <span aria-hidden="true"> / </span><b>{active[0]}</b></p>
        </div>
        <div className="topbar-right">
          <button className="palette-button" onClick={() => setPalette(true)}><Search size={16} /> Search <kbd>Ctrl K</kbd></button>
          {demo ? <Button asChild><Link href="/sign-up">Get started <ArrowUpRight size={14}/></Link></Button> :
            <Menu.Root>
              <Menu.Trigger className="avatar" aria-label="Open account menu">{initials}</Menu.Trigger>
              <Menu.Portal><Menu.Content align="end" sideOffset={8} className="dropdown">
                <Menu.Item className="dropdown-item" asChild><Link href="/workspace/settings"><Settings size={15}/> Account settings</Link></Menu.Item>
                <Menu.Item className="dropdown-item" asChild><form action={signOut}><button className="flex w-full items-center gap-2" type="submit"><LogOut size={15}/> Sign out</button></form></Menu.Item>
              </Menu.Content></Menu.Portal>
            </Menu.Root>}
        </div>
      </header>
      <motion.main key={path} id="main" className="workspace-body"
        initial={reducedMotion ? false : { opacity: 0.84 }} animate={{ opacity: 1 }}
        transition={{ duration: 0.18, ease: [0.16, 1, 0.3, 1] }}>{children}</motion.main>
    </div>
    <Modal open={palette} onOpenChange={setPalette} title="Search workspace" description="Find a page or look up a ticker, company, or owner.">
      <label className="field">Search<input value={term} onChange={(event) => setTerm(event.target.value)} placeholder="Try Holdings or TCS" /></label>
      <div className="command-results">
        {sections.filter(([label]) => label.toLowerCase().includes(term.toLowerCase())).map(([label, slug]) =>
          <Link key={label} onClick={() => setPalette(false)} href={slug ? `${root}/${slug}` : root}>{label}</Link>)}
        {search.data?.rows.map((trade) => <Link key={trade.id} onClick={() => setPalette(false)}
          href={`${root}/transactions${queryString({search: trade.ticker})}`}>{trade.ticker} · {trade.company} · {trade.owner}</Link>)}
      </div>
    </Modal>
  </div>;
}
