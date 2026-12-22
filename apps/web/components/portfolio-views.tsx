"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { useId, useMemo, useState, type ReactNode } from "react";
import { ArrowDownUp, ArrowRight, ArrowUpRight, BriefcaseBusiness, ChartPie, CircleDollarSign, FileUp, Layers3, ListFilter, Plus, Wallet } from "lucide-react";
import { api, count, dateLabel, jsonRequest, money, type Allocation, type Holding, type Portfolio, type Trade, type Workspace } from "@/lib/data";
import { Button, Empty, ErrorNotice, Modal, TableRegion } from "./ui";
import { useWorkspace } from "./workspace-context";

const ValueChart = dynamic(() => import("./charts").then((m) => m.ValueChart), { ssr: false, loading: () => <div className="chart-empty">Loading chart…</div> });
const AllocationChart = dynamic(() => import("./charts").then((m) => m.AllocationChart), { ssr: false });
const ActivityChart = dynamic(() => import("./charts").then((m) => m.ActivityChart), { ssr: false });

export function Card({ title, subtitle, children, action }: { title: string; subtitle?: string; children: ReactNode; action?: ReactNode }) {
  return <section className="surface"><div className="card-heading"><div><h2>{title}</h2>{subtitle && <p>{subtitle}</p>}</div>{action}</div>{children}</section>;
}

export function Pnl({ value }: { value: string | number | null }) {
  return <span className={value === null ? "muted" : Number(value) < 0 ? "negative" : "positive"}>{money(value)}</span>;
}

export function FilterBar({ data }: { data: Workspace }) {
  const { filters, update } = useWorkspace();
  const [dateError, setDateError] = useState("");
  const [expanded, setExpanded] = useState(false);
  const controls = useId();
  const active = Object.values(filters).filter(Boolean).length;
  function changeDate(field: "start" | "as_of", value: string) {
    const start = field === "start" ? value : filters.start;
    const end = field === "as_of" ? value : data.as_of;
    if ((value && value < "1900-01-01") || (start && end && start > end)) {
      setDateError("Choose an activity start date on or before the valuation date.");
      return;
    }
    setDateError("");
    update(field, value);
  }
  return <section className="no-print" aria-label="Portfolio filters">
    <Button className="mobile-filter-toggle" variant="secondary" aria-expanded={expanded} aria-controls={controls}
      onClick={() => setExpanded(!expanded)}><ListFilter size={16}/> Filters{active ? ` (${active} active)` : ""}
      <span className="muted">As of {dateLabel(data.as_of)}</span></Button>
    <div id={controls} className={`surface filters ${expanded ? "filters-expanded" : ""}`}>
    {(["owner", "source", "sector"] as const).map((field) => <label key={field} className="field">
      {field === "owner" ? "Owner" : field === "source" ? "Source" : "Sector"}
      <select value={filters[field]} onChange={(event) => update(field, event.target.value)}>
        <option value="">All {field === "owner" ? "owners" : field === "source" ? "sources" : "sectors"}</option>
        {data.filters[field].map((value) => <option key={value} value={value}>{value}</option>)}
      </select>
    </label>)}
    <label className="field">Activity from<input type="date" value={filters.start} min="1900-01-01" max={data.as_of} onChange={(event) => changeDate("start", event.target.value)} /></label>
    <label className="field">Valuation date<input type="date" value={filters.as_of || data.as_of} min={filters.start || "1900-01-01"} onChange={(event) => changeDate("as_of", event.target.value)} /></label>
    {dateError && <div className="form-full"><ErrorNotice error={dateError}/></div>}
    </div>
  </section>;
}

const kpis = [
  ["Reference value", "market_value", "sage", Wallet, "Latest eligible close per holding"],
  ["Total invested capital", "gross_purchases", "lavender", CircleDollarSign, "Purchases in the selected period"],
  ["Remaining cost basis", "cost_basis", "blue", Layers3, "Acquisition cost still invested"],
  ["Unrealized P/L", "unrealized_pl", "peach", ArrowUpRight, "Reference value less remaining cost"],
  ["Realized P/L", "realized_pl", "sage", ArrowDownUp, "Net sale proceeds less removed cost"],
  ["Holdings", "holdings_count", "butter", ChartPie, "Open owner, source, and ticker positions"],
  ["Portfolios", "portfolio_count", "lavender", BriefcaseBusiness, "Active portfolios in view"],
] as const;

function Metrics({ data }: { data: Workspace }) {
  const { demo, root } = useWorkspace();
  return <div className="stats-grid">{kpis.map(([label, field, color, Icon, detail], index) => {
    const value = data.metrics[field];
    const currency = field !== "holdings_count" && field !== "portfolio_count";
    return <div className={`surface metric-card ${index === 0 ? "metric-main" : ""}`} key={field}>
      <p className="metric-label">{label}<span className={`icon-tile tint-${color}`}><Icon /></span></p>
      <strong title={currency ? money(value) : String(value)} className={field.endsWith("_pl") && value !== null ? Number(value) < 0 ? "negative" : "positive" : ""}>
        {currency ? money(value, true) : count(Number(value))}
      </strong><p className="metric-detail">{index === 0 && value === null
        ? `${data.metrics.holdings_count - data.metrics.priced_count} positions need a dated close`
        : index === 0 && data.metrics.stale_count
          ? `${data.metrics.stale_count} positions use closes older than 7 days` : detail}</p>
      {index === 0 && value === null && !demo && <Link href={`${root}/holdings#prices`} className="text-link">Add reference prices</Link>}
    </div>;
  })}</div>;
}

function Checklist() {
  const { root } = useWorkspace();
  return <Card title="Set up your portfolio" subtitle="Add investment records to see your own balances and allocation."><ol className="list-rows">
    <li><Link className="text-link" href={`${root}/portfolios`}>Manage your portfolios <ArrowRight size={15}/></Link></li>
    <li><Link className="text-link" href={`${root}/imports`}>Import transactions from a CSV <ArrowRight size={15}/></Link></li>
    <li><Link className="text-link" href={`${root}/transactions?add=1`}>Enter a transaction manually <ArrowRight size={15}/></Link></li>
    <li><Link className="text-link" href={`${root}/holdings#prices`}>Add dated reference prices <ArrowRight size={15}/></Link></li>
  </ol></Card>;
}

export function InsightCard({ data }: { data: Workspace }) {
  const metric = data.metrics;
  const latest = data.history.at(-1);
  const previous = data.history.at(-2);
  const duplicate = data.runs.find((run) => run.duplicates > 0 && !run.reversed_at);
  const largest = data.allocations.ticker[0];
  const sector = data.allocations.sector[0];
  const gross = data.recent.map((trade) => ({ trade, amount: Number(trade.quantity) * Number(trade.unit_price) }))
    .sort((a, b) => a.amount - b.amount);
  const middle = Math.floor(gross.length / 2);
  const median = !gross.length ? 0 : gross.length % 2 ? gross[middle].amount : (gross[middle - 1].amount + gross[middle].amount) / 2;
  const largestTrade = gross.at(-1);
  const unusual = largestTrade && gross.length >= 4 && largestTrade.amount >= 3 * median;
  return <Card title="Portfolio insights" subtitle="Based on the selected positions and dated prices.">
    <ul className="list-rows">
      {largest && <li><div><b>{largest.name} is your largest ticker by remaining cost</b><p>{metric.largest_ticker_pct.toFixed(1)}% of open cost · HHI {metric.hhi.toFixed(3)} on a 0–1 scale.</p></div></li>}
      {sector && <li><div><b>{sector.name} has the largest sector allocation</b><p>{money(sector.cost_basis)} in remaining cost.</p></div></li>}
      {metric.priced_count !== metric.holdings_count && <li><div><b>{metric.holdings_count - metric.priced_count} positions need a reference price</b><p>Aggregate reference value and unrealized P/L are unavailable until every position is priced.</p></div></li>}
      {metric.stale_count > 0 && <li><div><b>{metric.stale_count} reference prices are older than 7 days</b><p>Age is measured from the valuation date.</p></div></li>}
      {latest && previous && <li><div><b>Open cost changed by {money(Number(latest.cost_basis) - Number(previous.cost_basis))}</b><p>Difference between the latest two chart dates. Purchases and sales can change this balance.</p></div></li>}
      {latest?.largest_ticker && previous?.largest_ticker && <li><div><b>Largest ticker allocation changed</b>
        <p>{previous.largest_ticker} · {previous.largest_ticker_pct.toFixed(1)}% to {latest.largest_ticker} · {latest.largest_ticker_pct.toFixed(1)}% of remaining cost.</p></div></li>}
      {duplicate && <li><div><b>{duplicate.duplicates} duplicates skipped in {duplicate.source}</b><p>Latest import in this view with duplicate findings.</p></div></li>}
      {largestTrade && <li><div><b>{largestTrade.trade.ticker} · {unusual ? "Unusually large trade" : "Largest recent trade"}</b>
        <p>{money(largestTrade.amount)} gross consideration.{unusual ? ` At least 3× the median of the last ${gross.length} trades.` : ""}</p></div></li>}
      {!largest && !largestTrade && <li><p>Portfolio insights appear after transactions are added.</p></li>}
    </ul>
  </Card>;
}

export function TradeTable({ rows, actions }: { rows: Trade[]; actions?: (trade: Trade) => ReactNode }) {
  if (!rows.length) return <Empty title="No transactions in this view">Try another search or date range, or add a transaction.</Empty>;
  return <TableRegion label="Transactions table"><table className="data-table"><thead><tr>
    <th scope="col">Security</th><th scope="col">Side</th><th scope="col">Portfolio / owner</th>
    <th scope="col">Quantity</th><th scope="col">Price</th><th scope="col">Fees</th><th scope="col">Trade date</th>
    {actions && <th scope="col">Actions</th>}
  </tr></thead><tbody>{rows.map((trade) => <tr key={trade.id}>
    <td><b>{trade.ticker}</b><small>{trade.company}</small></td>
    <td><span className={`status-pill ${trade.transaction_type === "SELL" ? "sell" : ""}`}>{trade.transaction_type}</span></td>
    <td>{trade.portfolio_name}<small>{trade.owner} · {trade.source}</small></td>
    <td>{Number(trade.quantity).toLocaleString("en-IN", { maximumFractionDigits: 6 })}</td><td>{money(trade.unit_price)}</td>
    <td>{money(trade.fees)}</td><td>{dateLabel(trade.transaction_date)}</td>{actions && <td>{actions(trade)}</td>}
  </tr>)}</tbody></table></TableRegion>;
}

export function Overview({ data }: { data: Workspace }) {
  const { root, demo } = useWorkspace();
  if (!data.recent.length) return <><Checklist /><InsightCard data={data}/></>;
  return <>
    <Metrics data={data}/>
    <div className="bento">
      <Card title="Portfolio value" subtitle={`As of ${dateLabel(data.as_of)} · INR`} action={<span className="status-pill">{data.metrics.priced_count}/{data.metrics.holdings_count} priced</span>}>
        <ValueChart data={data.history}/><div className="legend-key"><span>Reference value</span><span>Remaining cost</span></div>
      </Card>
      <Card title="Sector distribution" subtitle="Share of remaining cost"><AllocationChart data={data.allocations.sector}/></Card>
    </div>
    <div className="bento">
      <Card title="Recent transactions" action={<Link className="text-link" href={`${root}/transactions`}>View all <ArrowRight size={14}/></Link>}>
        <TradeTable rows={data.recent.slice(0, 4)}/>
      </Card>
      <Card title="Top holdings" subtitle="Ranked by remaining cost"><ul className="list-rows">{data.holdings.slice(0, 5).map((row) => <li key={holdingKey(row)}>
        <div><b>{row.ticker}</b><p>{row.portfolio_name} · {row.owner}</p></div><strong>{money(row.cost_basis, true)}</strong>
      </li>)}</ul></Card>
    </div>
    <div className="bento"><Card title="Latest imports" subtitle={`Latest selected trade · ${dateLabel(data.last_trade_date)}`}
      action={<Link className="text-link" href={`${root}/imports`}>Import data <FileUp size={14}/></Link>}>
      <ul className="list-rows">{data.runs.map((run) => <li key={run.id}><div><b>{run.source}</b><p>{dateLabel(run.created_at)}</p></div>
        <span className="status-pill">{run.reversed_at ? "Reversed" : `${run.accepted} accepted`}</span></li>)}</ul>
    </Card><InsightCard data={data}/></div>
    <Analytics data={data} compact />
    {!demo && <Link href={`${root}/transactions?add=1`} className="text-link"><Plus size={16}/> Add a transaction</Link>}
  </>;
}

function AllocationList({ rows }: { rows: Allocation[] }) {
  return <ul className="list-rows">{rows.map((row) => <li key={row.name}><span>{row.name}</span><b>{money(row.cost_basis)}</b></li>)}</ul>;
}

export function Analytics({ data, compact = false }: { data: Workspace; compact?: boolean }) {
  if (!data.recent.length) return <Empty title="No analytics yet">Import or add trades to see allocation and owner performance.</Empty>;
  return <>
    <div className="bento"><Card title="Investment activity" subtitle="Gross purchase and sale consideration by month"><ActivityChart data={data.activity}/></Card>
      <Card title="Portfolio allocation" subtitle="Remaining acquisition cost by portfolio"><AllocationList rows={data.allocations.portfolio_name}/></Card></div>
    <div className="bento">
      <Card title="Source allocation" subtitle="Remaining cost grouped by broker or source"><AllocationList rows={data.allocations.source}/></Card>
      <Card title="Ticker allocation" subtitle="Remaining cost by security"><AllocationChart data={data.allocations.ticker}/></Card>
    </div>
    {!compact && <Card title="Owner performance"><TableRegion label="Owner performance table"><table className="data-table"><thead><tr>
      {["Owner", "Purchases", "Remaining cost", "Reference value", "Realized P/L", "Unrealized P/L"].map((label) => <th scope="col" key={label}>{label}</th>)}
    </tr></thead><tbody>{data.owners.map((row) => <tr key={row.owner}><td>{row.owner}</td><td>{money(row.gross_purchases)}</td>
      <td>{money(row.cost_basis)}</td><td>{money(row.market_value)}</td><td><Pnl value={row.realized_pl}/></td><td><Pnl value={row.unrealized_pl}/></td></tr>)}</tbody></table></TableRegion></Card>}
  </>;
}

const holdingKey = (row: Holding) => [row.portfolio_id, row.owner, row.source, row.ticker].join("|");
const holdingColumns = [
  ["ticker", "Ticker"], ["company", "Company"], ["portfolio_name", "Portfolio"], ["quantity", "Quantity"], ["average_cost", "Average cost"],
  ["reference_price", "Reference price"], ["cost_basis", "Remaining cost"], ["market_value", "Market value"], ["unrealized_pl", "Unrealized P/L"],
  ["allocation_pct", "Allocation"],
] as const;

export function Holdings({ data }: { data: Workspace }) {
  const [search, setSearch] = useState("");
  const [hidden, setHidden] = useState<string[]>([]);
  const [sort, setSort] = useState<{ column: keyof Holding; descending: boolean }>({ column: "cost_basis", descending: true });
  const [page, setPage] = useState(0);
  const [detail, setDetail] = useState<Holding>();
  const { demo, root, scope } = useWorkspace();
  const rows = useMemo(() => data.holdings.filter((row) =>
    `${row.ticker} ${row.company} ${row.owner} ${row.portfolio_name}`.toLowerCase().includes(search.trim().toLowerCase()))
    .sort((a, b) => {
      const left = a[sort.column], right = b[sort.column];
      const order = left === null || right === null ? Number(left === null) - Number(right === null)
        : Number.isFinite(Number(left)) && Number.isFinite(Number(right)) ? Number(left) - Number(right)
        : String(left).localeCompare(String(right));
      return sort.descending ? -order : order;
    }), [data, search, sort]);
  const currentPage = Math.min(page, Math.max(0, Math.ceil(rows.length / 12) - 1));
  return <Card title="Open positions" subtitle="Grouped by portfolio, owner, source and ticker.">
    <div className="table-tools">
      <input type="search" aria-label="Search holdings" placeholder="Search holdings" value={search} onChange={(event) => { setSearch(event.target.value); setPage(0); }}/>
      <details className="column-picker"><summary className="button button-secondary">Columns</summary><div>
        {holdingColumns.map(([key, label]) => <label key={key}><input type="checkbox" checked={!hidden.includes(key)}
          onChange={() => setHidden((current) => current.includes(key) ? current.filter((field) => field !== key) : [...current, key])}/>{label}</label>)}</div></details>
      <Button variant="secondary" asChild><a href={`/api/data${demo ? "/demo" : ""}/reports/holdings${scope}`}>Export CSV</a></Button>
    </div>
    {rows.length === 0 ? <Empty title="No matching holdings" action={<Button asChild><Link href={`${root}/imports`}>Go to imports</Link></Button>}>
      Try a different filter or add a transaction.</Empty> :
      <><TableRegion label="Holdings table"><table className="data-table"><thead><tr>
        {holdingColumns.filter(([key]) => !hidden.includes(key)).map(([key, label]) => <th scope="col" key={key}
          aria-sort={sort.column === key ? (sort.descending ? "descending" : "ascending") : "none"}>
          <button onClick={() => setSort({ column: key, descending: sort.column === key && !sort.descending })}>
            {label}<ArrowDownUp size={12}/></button></th>)}<th scope="col">Details</th>
      </tr></thead><tbody>{rows.slice(currentPage * 12, currentPage * 12 + 12).map((row) => <tr key={holdingKey(row)}>
        {holdingColumns.filter(([key]) => !hidden.includes(key)).map(([key]) => <td key={key}>
          {key === "ticker" ? <b>{row[key]}</b> : key === "quantity" ? Number(row[key]).toLocaleString("en-IN") :
            key === "allocation_pct" ? `${Number(row[key]).toFixed(1)}%` :
            key === "company" || key === "portfolio_name" ? row[key] : money(row[key])}
          {key === "reference_price" && row.price_date && <small>{dateLabel(row.price_date)}{(row.price_age_days ?? 0) > 7 ? " · Stale" : ""}</small>}
        </td>)}
        <td><button className="text-link" onClick={() => setDetail(row)} aria-label={`Open ${row.ticker} details`}>View</button></td>
      </tr>)}</tbody></table></TableRegion>
      <div className="pager"><span>{rows.length} positions</span>
        <Button variant="secondary" disabled={currentPage === 0} onClick={() => setPage(currentPage - 1)}>Previous</Button>
        <Button variant="secondary" disabled={(currentPage + 1) * 12 >= rows.length} onClick={() => setPage(currentPage + 1)}>Next</Button></div></>}
    <Modal open={!!detail} onOpenChange={(open) => !open && setDetail(undefined)} title={detail?.ticker || "Security"}
      description={detail?.company || "Security details"}>{detail && <ul className="list-rows">
        <li>Portfolio <b>{detail.portfolio_name}</b></li><li>Owner / account <b>{detail.owner}</b></li><li>Source <b>{detail.source}</b></li>
        <li>Sector <b>{detail.sector}</b></li><li>Reference date <b>{dateLabel(detail.price_date)}</b></li>
        <li>Remaining cost <b>{money(detail.cost_basis)}</b></li><li>Unrealized P/L <b><Pnl value={detail.unrealized_pl}/></b></li>
    </ul>}</Modal>
  </Card>;
}

export function Portfolios({ data }: { data: Workspace }) {
  const { demo, root, update, refresh } = useWorkspace();
  const [editing, setEditing] = useState<Portfolio | "new">();
  const [error, setError] = useState<unknown>();
  const [busy, setBusy] = useState(false);
  const portfolio = editing !== "new" ? editing : undefined;
  async function save(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault(); setError(undefined); setBusy(true);
    const values = Object.fromEntries(new FormData(event.currentTarget));
    const payload = { name: values.name, color: values.color, icon: values.icon, ...(portfolio ? { archived: values.archived === "on" } : {}) };
    try {
      await api(portfolio ? `/portfolios/${portfolio.id}` : "/portfolios", jsonRequest(portfolio ? "PATCH" : "POST", payload));
      setEditing(undefined); await refresh("Portfolio saved.");
    } catch (error) { setError(error); } finally { setBusy(false); }
  }
  const icons = { wallet: Wallet, chart: ChartPie, users: Layers3, briefcase: BriefcaseBusiness };
  return <>
    {!demo && <div className="actions"><Button onClick={() => { setError(undefined); setEditing("new"); }}><Plus size={16}/> Create portfolio</Button></div>}
    <div className="portfolio-grid">{data.portfolios.map((item) => {
      const Icon = icons[item.icon as keyof typeof icons] || Wallet;
      return <article className="surface portfolio-card" key={item.id}><span className={`icon-tile tint-${item.color}`}><Icon size={19}/></span>
        <div><h2>{item.name}</h2><p className="muted">{item.archived_at ? "Archived" : "Active portfolio"}</p></div>
        <div className="actions"><Button asChild variant="secondary" onClick={() => update("portfolio_id", item.id)}>
          <Link href={root}>Open portfolio <ArrowRight size={14}/></Link></Button>
          {!demo && <Button variant="ghost" onClick={() => { setError(undefined); setEditing(item); }}>Edit</Button>}</div>
      </article>;
    })}</div>
    <Modal open={!!editing} onOpenChange={(open) => !open && setEditing(undefined)} title={portfolio ? "Edit portfolio" : "Create portfolio"}
      description="Choose a name, colour and icon for the workspace.">
      <form key={portfolio?.id || "new"} className="form-grid" onSubmit={save}>
        <label className="field form-full">Name<input name="name" required maxLength={80} defaultValue={portfolio?.name}/></label>
        <label className="field">Colour<select name="color" defaultValue={portfolio?.color || "sage"}>
          {["sage", "lavender", "peach", "blue", "butter"].map((color) => <option key={color}>{color}</option>)}</select></label>
        <label className="field">Icon<select name="icon" defaultValue={portfolio?.icon || "wallet"}>
          {Object.keys(icons).map((icon) => <option key={icon}>{icon}</option>)}</select></label>
        {portfolio && <label className="form-full"><input type="checkbox" name="archived" defaultChecked={!!portfolio.archived_at}/> Archive portfolio</label>}
        <div className="form-full"><ErrorNotice error={error}/></div><Button disabled={busy} type="submit">Save portfolio</Button>
      </form>
    </Modal>
  </>;
}

export function Historical({ data }: { data: Workspace }) {
  const { demo, filters, refresh } = useWorkspace();
  const [error, setError] = useState<unknown>();
  const [busy, setBusy] = useState(false);
  async function save() {
    setBusy(true); setError(undefined);
    try {
      const result = await api<{ created: boolean }>("/snapshots", jsonRequest("POST", { portfolio_id: filters.portfolio_id || null, as_of: data.as_of }));
      await refresh(result.created ? "Snapshot saved." : "A snapshot already exists for that date.");
    } catch (error) { setError(error); } finally { setBusy(false); }
  }
  return <>
    <Card title="As-of portfolio history" subtitle="Each point uses transactions and dated prices available on that date. Missing reference coverage creates gaps."
      action={!demo && <Button disabled={busy} onClick={save}>Save snapshot</Button>}>
      <ErrorNotice error={error}/><ValueChart data={data.history}/><div className="legend-key"><span>Reference value</span><span>Remaining cost</span></div></Card>
    <Card title={demo ? "Synthetic historical checkpoints" : "Saved snapshots"} subtitle={demo ? "Historical figures use synthetic trades and dated prices." : "Snapshots retain totals at creation for the whole portfolio scope."}>
      {(!demo && !data.snapshots.length) || (demo && !data.history.length) ? <Empty title="No snapshots yet">Choose a date with accepted trades and save a snapshot.</Empty> :
        <TableRegion label="Snapshot table"><table className="data-table"><thead><tr><th scope="col">As of</th><th scope="col">Remaining cost</th>
          <th scope="col">Reference value</th><th scope="col">Realized P/L</th></tr></thead><tbody>
          {(demo ? data.history.slice().reverse().map((row) => ({ key: row.as_of, as_of: row.as_of, metrics: row })) :
            data.snapshots.map((row) => ({ key: row.id, ...row }))).map((row) => <tr key={row.key}>
            <td>{dateLabel(row.as_of)}</td><td>{money(row.metrics.cost_basis)}</td><td>{money(row.metrics.market_value)}</td>
            <td><Pnl value={row.metrics.realized_pl}/></td></tr>)}</tbody></table></TableRegion>}
    </Card>
  </>;
}
