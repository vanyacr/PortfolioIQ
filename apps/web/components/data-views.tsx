"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useSearchParams } from "next/navigation";
import Link from "next/link";
import { ArrowDownToLine, FileUp, Plus, ShieldCheck } from "lucide-react";
import { api, dateLabel, jsonRequest, money, queryString, today,
  type Fields, type Finding, type Portfolio, type Price, type Quality, type Run, type Trade, type Workspace } from "@/lib/data";
import { Card, TradeTable } from "./portfolio-views";
import { Button, Empty, ErrorNotice, Modal, Skeleton, TableRegion } from "./ui";
import { useWorkspace } from "./workspace-context";

export const brokers = {
  cedar: "Cedar Direct", harbor: "Harbor Securities", meridian: "Meridian Investments", quartz: "Quartz Wealth",
};
type Broker = keyof typeof brokers;
type Draft = { file: File; details: Inspection; options: Mapping; preview?: Preview; confirmed?: Preview };
type Inspection = { adapter: string; source_name: string; headers: string[]; mapping: Record<string,string>; delimiter: string; date_format: string };
type Mapping = Pick<Inspection, "adapter" | "source_name" | "mapping" | "delimiter" | "date_format"> & { number_format: string };
type Preview = Pick<Run, "source" | "accepted" | "duplicates" | "rejected" | "processed" | "missing"> & {
  preview: (Fields & {source_row: number})[]; findings: Finding[]; run_id?: string;
};

const mappingFields = [
  ["owner", "Owner / account"], ["ticker", "Ticker"], ["company", "Company"], ["sector", "Sector"],
  ["transaction_type", "Side"], ["quantity", "Quantity"], ["unit_price", "Unit price"], ["currency", "Currency"],
  ["transaction_date", "Trade date"], ["external_id", "External ID (optional)"], ["fees", "Fees (optional)"],
] as const;

function Findings({ rows }: { rows: Finding[] }) {
  if (!rows.length) return <p className="muted">No validation findings in this selection.</p>;
  return <TableRegion label="Validation findings table"><table className="data-table"><thead><tr>
    {["CSV row", "Source", "Outcome", "Reason"].map((label) => <th scope="col" key={label}>{label}</th>)}
  </tr></thead><tbody>{rows.map((row, index) => <tr key={row.id || `${row.run_id || ""}-${row.source_row}-${index}`}>
    <td>{row.source_row}</td><td>{row.source || "Current file"}{row.filename && <small>{row.filename}</small>}</td>
    <td><span className={`status-pill ${row.disposition === "rejected" ? "sell" : "warn"}`}>{row.disposition || "rejected"}</span></td>
    <td className="wrap">{row.message}<small>{row.code}</small></td>
  </tr>)}</tbody></table></TableRegion>;
}

function AuditTable({ runs, onInspect, onReverse }: { runs: Run[]; onInspect?: (id: string) => void; onReverse?: (run: Run) => void }) {
  return runs.length ? <TableRegion label="Import run history table"><table className="data-table"><thead><tr>
    {["File / source", "Imported", "Accepted", "Rejected", "Duplicates", "Status", ...(onInspect || onReverse ? ["Actions"] : [])]
      .map((label) => <th scope="col" key={label}>{label}</th>)}
  </tr></thead><tbody>{runs.map((run) => <tr key={run.id}><td><b>{run.filename}</b><small>{run.source}</small></td>
    <td>{dateLabel(run.created_at)}</td><td>{run.accepted}</td><td>{run.rejected}</td><td>{run.duplicates}</td>
    <td><span className={`status-pill ${run.reversed_at ? "warn" : ""}`}>{run.reversed_at ? "Reversed" : "Complete"}</span></td>
    {(onInspect || onReverse) && <td><div className="actions">
      {onInspect && <button className="text-link" onClick={() => onInspect(run.id)}>Inspect</button>}
      {onReverse && !run.reversed_at && <button className="text-link" onClick={() => onReverse(run)}>Reverse</button>}
    </div></td>}
  </tr>)}</tbody></table></TableRegion> : <Empty title="No import activity">Import trades to start the source audit trail.</Empty>;
}

export function PortfolioSelect({ portfolios, value, onChange }: { portfolios: Portfolio[]; value: string; onChange: (value: string) => void }) {
  return <label className="field">Destination portfolio<select value={value} onChange={(event) => onChange(event.target.value)}>
    <option value="">Choose a portfolio</option>{portfolios.filter((row) => !row.archived_at).map((row) => <option key={row.id} value={row.id}>{row.name}</option>)}
  </select></label>;
}

function DemoImport() {
  const { practice, setPractice, query, refresh } = useWorkspace();
  const [source, setSource] = useState<Broker>("cedar");
  const [preview, setPreview] = useState<Run>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>();
  async function validate() {
    setBusy(true); setError(undefined);
    try {
      const data = await api<Workspace>("/demo" + queryString({ practice: [...new Set([...practice, source])].join(",") }));
      const target = data.portfolios.find((portfolio) => portfolio.name === "Practice imports");
      const run = data.runs.find((item) => item.portfolio_id === target?.id && item.source === brokers[source]);
      if (!run) throw new Error("The sample could not be validated.");
      setPreview(run);
    } catch (error) { setError(error); } finally { setBusy(false); }
  }
  return <Card title="Practice a sample import" subtitle="The sample is parsed by the same validation pipeline. This demo session stays separate from private workspaces.">
    <div className="form-stack">
      <label className="field">Synthetic broker<select value={source} onChange={(event) => { setSource(event.target.value as Broker); setPreview(undefined); }}>
        {Object.entries(brokers).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></label>
      <div className="button-row"><Button disabled={busy} onClick={validate}>Preview sample</Button>
        <Button asChild variant="secondary"><a href={`/api/data/samples/${source}`}><ArrowDownToLine size={16}/> Download sample CSV</a></Button></div>
      <ErrorNotice error={error}/>
      {preview && <div className="notice" role="status">{practice.includes(source)
        ? `This sample is already in your practice portfolio. ${preview.accepted} trades were accepted on its first load.`
        : `${preview.accepted} accepted · ${preview.rejected} rejected · ${preview.duplicates} duplicates`}</div>}
      {preview && <div className="button-row"><Button disabled={practice.includes(source)} onClick={() => {
        setPractice([...practice, source]); setPreview(undefined); void refresh("Sample imported into Practice imports.");
      }}>Confirm sample import</Button><Button variant="ghost" onClick={() => setPreview(undefined)}>Cancel preview</Button></div>}
      {practice.length > 0 && <Button variant="ghost" onClick={() => { setPractice([]); setPreview(undefined); void refresh("Demo reset."); }}>Reset demo imports</Button>}
      {query.data && <AuditTable runs={query.data.runs} />}
    </div>
  </Card>;
}

function RealImport({ data }: { data: Workspace }) {
  const { filters, refresh, root } = useWorkspace();
  const [portfolio, setPortfolio] = useState(filters.portfolio_id || data.portfolios.find((row) => !row.archived_at)?.id || "");
  const [drafts, setDrafts] = useState<Draft[]>([]);
  const [selected, setSelected] = useState(0);
  const [loading, setLoading] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [error, setError] = useState<unknown>();
  const draft = drafts[selected];
  async function add(files: FileList | File[]) {
    setLoading(true); setError(undefined);
    if (files.length + drafts.length > 12) { setError("Add up to 12 CSV files per queue."); setLoading(false); return; }
    const newDrafts: Draft[] = [];
    for (const file of Array.from(files)) {
      try {
        if (!file.name.toLowerCase().endsWith(".csv") || !file.size || file.size > 4 * 1024 * 1024)
          throw new Error(`${file.name}: choose a nonempty CSV up to 4 MiB.`);
        const body = new FormData(); body.set("file", file);
        const details = await api<Inspection>("/imports/inspect", { method: "POST", body });
        newDrafts.push({ file, details, options: { adapter: details.adapter, source_name: details.source_name,
          mapping: details.mapping, delimiter: details.delimiter, date_format: details.date_format, number_format: "dot" } });
      } catch (error) { setError(error); }
    }
    setDrafts((items) => [...items, ...newDrafts]); setLoading(false);
  }
  function changeOptions(patch: Partial<Mapping>) {
    setDrafts((items) => items.map((item, index) => index === selected ? { ...item, options: { ...item.options, ...patch }, preview: undefined } : item));
  }
  async function run(mode: "preview" | "commit") {
    if (!portfolio || !draft) return;
    setLoading(true); setError(undefined);
    try {
      const body = new FormData(); body.set("file", draft.file); body.set("portfolio_id", portfolio);
      body.set("options", JSON.stringify(draft.options));
      const result = await api<Preview>(`/imports/${mode}`, { method: "POST", body });
      setDrafts((items) => items.map((item, index) => index === selected ?
        { ...item, preview: result, confirmed: mode === "commit" ? result : undefined } : item));
      if (mode === "commit") await refresh(`Imported ${result.accepted} trades from ${draft.file.name}.`);
    } catch (error) { setError(error); } finally { setLoading(false); }
  }
  return <>
    <Card title="Upload broker transactions" subtitle="Use a trade or transaction statement with individual buys and sells. A holdings statement lists current balances and cannot reconstruct cost basis.">
      <div className="form-stack">
        {!data.portfolios.some((row) => !row.archived_at) && <Empty title="Create a portfolio first"
          action={<Button asChild><Link href={`${root}/portfolios`}>Manage portfolios</Link></Button>}>A portfolio is the destination for imported trades.</Empty>}
        <PortfolioSelect portfolios={data.portfolios} value={portfolio} onChange={(value) => {
          setPortfolio(value); setDrafts((items) => items.map((item) => item.confirmed ? item : { ...item, preview: undefined }));
        }}/>
        <div className={`upload-zone ${dragging ? "dragging" : ""}`} onDragOver={(event) => { event.preventDefault(); setDragging(true); }}
          onDragLeave={() => setDragging(false)} onDrop={(event) => {
            event.preventDefault(); setDragging(false); if (!loading) void add(event.dataTransfer.files);
          }}>
          <label className="field"><span className="flex items-center gap-2"><FileUp size={18}/> Drop CSVs or choose files</span>
            <input type="file" accept=".csv,text/csv" multiple disabled={loading} onChange={(event) => {
              if (event.target.files) void add(Array.from(event.target.files)); event.target.value = "";
            }}/></label>
          <p className="muted">Up to 12 files in the queue, 4 MiB and 5,000 rows per file.</p>
        </div>
        <p className="muted">Compare your column headers with the template, then preview the mapping before saving any trades.</p>
        <div className="actions"><Button variant="secondary" asChild><Link prefetch={false} href="/api/data/samples/generic" download>Download CSV template</Link></Button>
          <Button variant="ghost" asChild><Link prefetch={false} href="/api/data/samples/generic-indian" download>Indian-format example</Link></Button>
          {drafts.length > 0 && <Button variant="ghost" disabled={loading} onClick={() => { setDrafts([]); setSelected(0); setError(undefined); }}>Clear upload queue</Button>}</div>
        <ErrorNotice error={error}/>
        {drafts.length > 0 && <div className="upload-queue" aria-label="Upload queue">
          {drafts.map((item, index) => <Button key={`${item.file.name}-${index}`} disabled={loading} variant="secondary" aria-current={selected === index ? "step" : undefined}
            onClick={() => { setSelected(index); setError(undefined); }}>{item.file.name}{item.confirmed ? " · Imported" : ""}</Button>)}</div>}
      </div>
    </Card>
    {draft && <Card title={draft.confirmed ? "Import complete" : "Review source mapping"} subtitle={draft.file.name}>
      <div className="form-stack">
        {!draft.confirmed && <>
          <label className="field">Source format<select value={draft.options.adapter} disabled={loading} onChange={(event) => changeOptions({ adapter: event.target.value })}>
            <option value="generic">Generic CSV mapping</option>{Object.entries(brokers).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></label>
          {draft.options.adapter === "generic" && <div className="form-grid">
            <label className="field">Source label<input maxLength={80} value={draft.options.source_name} onChange={(event) => changeOptions({source_name: event.target.value})}/></label>
            <label className="field">Date format<select value={draft.options.date_format} onChange={(event) => changeOptions({ date_format: event.target.value })}>
              <option value="%Y-%m-%d">YYYY-MM-DD</option><option value="%d/%m/%Y">DD/MM/YYYY</option>
              <option value="%d-%m-%Y">DD-MM-YYYY</option><option value="%d.%m.%Y">DD.MM.YYYY</option>
              <option value="%d-%b-%Y">DD-Mon-YYYY</option><option value="%Y%m%d">YYYYMMDD</option></select></label>
            <label className="field">Number format<select value={draft.options.number_format} onChange={(event) => changeOptions({ number_format: event.target.value })}>
              <option value="dot">1,234,567.89</option><option value="indian">12,34,567.89 (Indian)</option>
              <option value="comma">1.234,56</option><option value="space">1 234.56</option><option value="underscore">1_234.56</option></select></label>
            {mappingFields.map(([key, label]) => <label className="field" key={key}>{label}<select value={draft.options.mapping[key] || ""}
              onChange={(event) => changeOptions({ mapping: { ...draft.options.mapping, [key]: event.target.value } })}>
              <option value="">Choose a column</option>{draft.details.headers.map((column) => <option value={column} key={column}>{column}</option>)}</select></label>)}
          </div>}
          <div className="button-row">
            <Button disabled={loading || !portfolio} onClick={() => run("preview")}>Validate and preview</Button>
            {draft.preview && <Button disabled={loading} variant="ghost" onClick={() => changeOptions({})}>Cancel preview</Button>}
          </div>
        </>}
        {draft.preview && <>
          <p className="notice" role="status">{draft.preview.accepted} accepted · {draft.preview.rejected} rejected · {draft.preview.duplicates} duplicates</p>
          {draft.preview.preview.length > 0 && <TableRegion label="Import preview table"><table className="data-table">
            <thead><tr>{["Row", "Ticker", "Owner", "Side", "Quantity", "Price", "Fees", "Trade date"].map((label) => <th scope="col" key={label}>{label}</th>)}</tr></thead>
            <tbody>{draft.preview.preview.map((row) => <tr key={row.source_row}><td>{row.source_row}</td><td>{row.ticker}</td><td>{row.owner}</td>
              <td>{row.transaction_type}</td><td>{row.quantity}</td><td>{money(row.unit_price)}</td><td>{money(row.fees)}</td><td>{dateLabel(row.transaction_date)}</td></tr>)}</tbody>
          </table></TableRegion>}
          <Findings rows={draft.preview.findings}/>
          {!draft.confirmed && <Button disabled={loading} onClick={() => run("commit")}>Confirm import</Button>}
        </>}
        {loading && <p className="muted" role="status">Processing CSV…</p>}
      </div>
    </Card>}
    <Card title="Latest import runs" action={<Link className="text-link" href={`${root}/quality`}>Full audit history</Link>}><AuditTable runs={data.runs}/></Card>
  </>;
}

export function Imports({ data }: { data: Workspace }) {
  const { demo } = useWorkspace();
  return demo ? <DemoImport/> : <RealImport data={data}/>;
}

export function QualityCenter() {
  const { demo, filters, practice, refresh, scope } = useWorkspace();
  const [runId, setRunId] = useState("");
  const [reverse, setReverse] = useState<Run>();
  const [error, setError] = useState<unknown>();
  const [busy, setBusy] = useState(false);
  const query = useQuery({ queryKey: [demo ? "demo" : "private", "quality", practice.join(","), filters.portfolio_id],
    queryFn: () => api<Quality>((demo ? "/demo/quality" : "/quality") + queryString({
      portfolio_id: filters.portfolio_id, practice: demo ? practice.join(",") : undefined,
    })),
  });
  if (query.isPending) return <Skeleton/>;
  if (query.error) return <ErrorNotice error={query.error}/>;
  const data = query.data;
  const totals = data.sources.reduce((current, row) => ({
    processed: current.processed + row.processed, accepted: current.accepted + row.accepted,
    rejected: current.rejected + row.rejected, duplicates: current.duplicates + row.duplicates, missing: current.missing + row.missing,
  }), { processed: 0, accepted: 0, rejected: 0, duplicates: 0, missing: 0 });
  return <>
    <div className="stats-grid">{Object.entries(totals).map(([key, value]) => <div className="surface metric-card" key={key}>
      <p className="metric-label">{key === "missing" ? "Rows with missing data" : key[0].toUpperCase() + key.slice(1)}</p><strong>{value}</strong>
    </div>)}</div>
    <Card title="Source quality and freshness" subtitle="Quality = accepted ÷ processed. Completeness = rows without missing required fields ÷ processed.">
      {data.sources.length ? <TableRegion label="Source quality table"><table className="data-table"><thead><tr>
        {["Source", "Quality score", "Completeness", "Latest import"].map((label) => <th scope="col" key={label}>{label}</th>)}
      </tr></thead><tbody>{data.sources.map((row) => <tr key={row.source}><td>{row.source}</td><td>{row.quality_pct.toFixed(1)}%</td>
        <td>{row.completeness_pct.toFixed(1)}%</td><td>{dateLabel(row.latest)}</td></tr>)}</tbody></table></TableRegion>
        : <Empty title="No quality scores yet">Once you import CSVs, source scores and freshness appear here.</Empty>}
    </Card>
    <div className="bento">{([["Finding categories", data.categories], ["Missing required fields", data.fields]] as const).map(([title, counts]) =>
      <Card key={title} title={title}><ul className="list-rows">{Object.entries(counts).map(([field, value]) =>
        <li key={field}><span>{field.replaceAll("_", " ")}</span><b>{value}</b></li>)}
        {!Object.keys(counts).length && <li>No findings in this selection.</li>}</ul></Card>)}</div>
    <Card title="Import audit history" subtitle="Reversals retain the original outcome counts for audit.">
      <AuditTable runs={data.runs} onInspect={setRunId} onReverse={demo ? undefined : (run) => { setError(undefined); setReverse(run); }}/>
    </Card>
    <Card title="Validation findings" action={<Button asChild variant="secondary">
      <a href={`/api/data${demo ? "/demo" : ""}/reports/rejected${scope}`}>Export rejected records</a></Button>}>
      <label className="field mb-3">Import run<select value={runId} onChange={(event) => setRunId(event.target.value)}>
        <option value="">All imports</option>{data.runs.map((run) => <option key={run.id} value={run.id}>{run.filename} · {dateLabel(run.created_at)}</option>)}</select></label>
      <Findings rows={data.errors.filter((row) => !runId || row.run_id === runId)}/>
    </Card>
    <Modal open={!!reverse} onOpenChange={(open) => !open && setReverse(undefined)} title="Reverse this import?"
      description="Remove trades accepted by this run. The audit remains. Reversal is refused if a later sell would oversell.">
      <ErrorNotice error={error}/><div className="actions mt-3"><Button variant="danger" disabled={busy} onClick={async () => {
        setBusy(true); setError(undefined);
        try { await api(`/imports/${reverse?.id}/reverse`, { method: "POST" }); setReverse(undefined); await refresh("Import reversed."); }
        catch (error) { setError(error); } finally { setBusy(false); }
      }}>Reverse import</Button><Button variant="ghost" onClick={() => setReverse(undefined)}>Cancel</Button></div>
    </Modal>
  </>;
}

type TransactionPage = { rows: Trade[]; has_more: boolean };
export function Transactions({ data }: { data: Workspace }) {
  const { demo, root, filters, practice, refresh } = useWorkspace();
  const searchParams = useSearchParams();
  const [search, setSearch] = useState(searchParams.get("search") || "");
  const [source, setSource] = useState(filters.source);
  const [start, setStart] = useState(filters.start);
  const [end, setEnd] = useState(filters.as_of);
  const [offset, setOffset] = useState(0);
  const [editing, setEditing] = useState<Trade | "new" | undefined>(!demo && searchParams.get("add") === "1" ? "new" : undefined);
  const [deleting, setDeleting] = useState<Trade>();
  const [lineage, setLineage] = useState<Trade>();
  const [error, setError] = useState<unknown>();
  const [busy, setBusy] = useState(false);
  const [portfolio, setPortfolio] = useState(filters.portfolio_id || data.portfolios.find((row) => !row.archived_at)?.id || "");
  const selected = editing === "new" ? undefined : editing;
  const query = queryString({ portfolio_id: filters.portfolio_id, search, source, start, end, offset, limit: 20,
    practice: demo ? practice.join(",") : undefined });
  const trades = useQuery({ queryKey: [demo ? "demo" : "private", "trades", query],
    queryFn: () => api<TransactionPage>((demo ? "/demo/transactions" : "/transactions") + query) });
  async function save(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault(); setError(undefined); setBusy(true);
    const fields = Object.fromEntries(new FormData(event.currentTarget));
    if (selected?.run_id) fields.source = selected.source;
    try {
      await api(selected ? `/transactions/${selected.id}` : "/transactions",
        jsonRequest(selected ? "PATCH" : "POST", { ...fields, fees: fields.fees || "0", currency: "INR",
          ...(!selected ? { portfolio_id: portfolio } : {}) }));
      setEditing(undefined); await refresh("Transaction saved.");
    } catch (error) { setError(error); } finally { setBusy(false); }
  }
  return <Card title="Transaction ledger" subtitle="Search, filter and review the original source of each imported trade."
    action={!demo && <Button onClick={() => { setError(undefined); setEditing("new"); }}><Plus size={16}/> Add transaction</Button>}>
    <div className="table-tools">
      <input type="search" aria-label="Search transactions" placeholder="Search trades" value={search} onChange={(event) => { setSearch(event.target.value); setOffset(0); }}/>
      <label className="field">Source<select value={source} onChange={(event) => { setSource(event.target.value); setOffset(0); }}>
        <option value="">All sources</option>{data.filters.source.map((key) => <option key={key}>{key}</option>)}</select></label>
      <label className="field">From<input type="date" value={start} onChange={(event) => { setStart(event.target.value); setOffset(0); }}/></label>
      <label className="field">Through<input type="date" value={end} onChange={(event) => { setEnd(event.target.value); setOffset(0); }}/></label>
    </div>
    {trades.isPending ? <Skeleton/> : trades.error ? <ErrorNotice error={trades.error}/> :
      <><TradeTable rows={trades.data.rows} actions={(trade) => <div className="actions">
        <button className="text-link" onClick={() => setLineage(trade)}>Source</button>
        {!demo && <><button className="text-link" onClick={() => { setError(undefined); setEditing(trade); }}>Edit</button>
          <button className="text-link" onClick={() => { setError(undefined); setDeleting(trade); }}>Delete</button></>}
      </div>}/>
      <div className="pager"><span>Page {offset / 20 + 1}</span><Button disabled={!offset} variant="secondary" onClick={() => setOffset(offset - 20)}>Previous</Button>
        <Button disabled={!trades.data.has_more} variant="secondary" onClick={() => setOffset(offset + 20)}>Next</Button></div></>}
    <Modal open={!!editing} onOpenChange={(open) => !open && setEditing(undefined)} title={selected ? "Edit transaction" : "Add a transaction"}
      description="Enter INR values. A sale must have enough earlier shares in the same portfolio, owner and source.">
      <form key={selected?.id || "new"} className="form-grid" onSubmit={save}>
        {!selected && <div className="form-full"><PortfolioSelect portfolios={data.portfolios} value={portfolio} onChange={setPortfolio}/></div>}
        {([["owner", "Owner or account"], ["source", "Source"], ["ticker", "Ticker"], ["company", "Company"], ["sector", "Sector"]] as const).map(([field, label]) =>
          <label className="field" key={field}>{label}<input name={field} required maxLength={field === "ticker" ? 20 : 80}
            readOnly={field === "source" && !!selected?.run_id} defaultValue={selected?.[field] || (field === "source" ? "Manual" : "")}/></label>)}
        <label className="field">Side<select name="transaction_type" defaultValue={selected?.transaction_type || "BUY"}><option>BUY</option><option>SELL</option></select></label>
        <label className="field">Trade date<input name="transaction_date" type="date" required max={today()} defaultValue={selected?.transaction_date || today()}/></label>
        {([["quantity", "Quantity"], ["unit_price", "Price in INR"], ["fees", "Fees in INR"]] as const).map(([field, label]) =>
          <label className="field" key={field}>{label}<input type="number" inputMode="decimal" name={field} min={field === "fees" ? "0" : "0.00000001"}
            step="any" required={field !== "fees"} defaultValue={selected?.[field] || (field === "fees" ? "0" : "")}/></label>)}
        <div className="form-full"><ErrorNotice error={error}/></div><Button type="submit" disabled={busy || (!selected && !portfolio)}>Save transaction</Button>
      </form>
      {!selected && !portfolio && <Link className="text-link mt-3" href={`${root}/portfolios`}>Create a portfolio</Link>}
    </Modal>
    <Modal open={!!lineage} onOpenChange={(open) => !open && setLineage(undefined)} title="Transaction lineage" description={lineage?.run_id ? "Original import information" : "Manually entered transaction"}>
      {lineage && <ul className="list-rows"><li>Source <b>{lineage.source}</b></li><li>File <b>{lineage.filename || "Manual entry"}</b></li>
        {lineage.run_id && <><li>Run <b className="break-all">{lineage.run_id}</b></li><li>CSV row <b>{lineage.source_row}</b></li>
          <li>SHA-256 <b className="break-all">{lineage.sha256 || "Synthetic fixture"}</b></li></>}</ul>}
    </Modal>
    <Modal open={!!deleting} onOpenChange={(open) => !open && setDeleting(undefined)} title="Delete this transaction?"
      description="The portfolio recalculates after deletion. A trade needed to support a later sale cannot be deleted.">
      <ErrorNotice error={error}/><div className="actions mt-3"><Button variant="danger" disabled={busy} onClick={async () => {
        setBusy(true); setError(undefined);
        try { await api(`/transactions/${deleting?.id}`, { method: "DELETE" }); setDeleting(undefined); await refresh("Transaction deleted."); }
        catch (error) { setError(error); } finally { setBusy(false); }
      }}>Delete transaction</Button><Button variant="ghost" onClick={() => setDeleting(undefined)}>Cancel</Button></div>
    </Modal>
  </Card>;
}

export function ReferencePrices() {
  const { demo, practice, refresh } = useWorkspace();
  const [mode, setMode] = useState<"manual" | "csv">();
  const [error, setError] = useState<unknown>();
  const [findings, setFindings] = useState<Finding[]>([]);
  const [busy, setBusy] = useState(false);
  const [page, setPage] = useState(0);
  const query = useQuery({ queryKey: [demo ? "demo" : "private", "prices", practice.join(",")],
    queryFn: () => api<Price[]>(demo ? "/demo/prices" + queryString({practice: practice.join(",")}) : "/prices") });
  async function save(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError(undefined);
    const form = new FormData(event.currentTarget);
    try {
      if (mode === "csv") {
        const result = await api<{ accepted: number; rejected: number; duplicates: number; findings: Finding[] }>(
          "/prices/import", { method: "POST", body: form });
        await refresh(`${result.accepted} prices added · ${result.rejected} rejected · ${result.duplicates} duplicates`);
        setFindings(result.findings);
      } else {
        const result = await api<{created: boolean}>("/prices", jsonRequest("POST", { ...Object.fromEntries(form), currency: "INR" }));
        await refresh(result.created ? "Reference price added." : "This reference price already exists.");
      }
      setMode(undefined);
    } catch (error) { setError(error); } finally { setBusy(false); }
  }
  return <section id="prices"><Card title="Reference prices" subtitle={demo ? "Synthetic closes for this demo. Values are dated." : "Add dated INR closes for securities you hold. Values are dated."}>
    {!demo && <div className="actions mb-3"><Button variant="secondary" onClick={() => { setError(undefined); setMode("manual"); }}>Add a price</Button>
      <Button variant="secondary" onClick={() => { setError(undefined); setMode("csv"); }}>Upload prices</Button>
      <Button variant="ghost" asChild><Link prefetch={false} href="/api/data/samples/prices" download>Download synthetic price example</Link></Button></div>}
    <ErrorNotice error={query.error}/>
    {query.data?.length ? <><TableRegion label="Reference price table"><table className="data-table"><thead><tr>
      {["Ticker", "Price date", "INR close", "Origin"].map((label) => <th key={label} scope="col">{label}</th>)}
    </tr></thead><tbody>{query.data.slice().reverse().slice(page * 20, page * 20 + 20).map((row) => <tr key={`${row.ticker}-${row.price_date}`}>
      <td>{row.ticker}</td><td>{dateLabel(row.price_date)}</td><td>{money(row.close_price)}</td><td>{row.origin || "Synthetic"}</td>
    </tr>)}</tbody></table></TableRegion>
      <div className="pager"><span>{query.data.length} dated closes</span>
        <Button variant="secondary" disabled={page === 0} onClick={() => setPage(page - 1)}>Previous</Button>
        <Button variant="secondary" disabled={(page + 1) * 20 >= query.data.length} onClick={() => setPage(page + 1)}>Next</Button></div>
    </> : <Empty title="No reference prices">Use manual entry or upload an INR close CSV after adding trades.</Empty>}
    {findings.length > 0 && <div className="mt-3"><Findings rows={findings}/></div>}
  </Card>
    <Modal open={!!mode} onOpenChange={(open) => !open && setMode(undefined)} title={mode === "csv" ? "Upload reference prices" : "Add a reference price"}
      description={mode === "csv" ? "CSV columns: ticker, price_date, close_price, currency." : "Enter a dated INR close for an existing ticker."}>
      <form className="form-stack" onSubmit={save}>
        {mode === "csv" ? <label className="field">Choose price CSV<input type="file" name="file" required accept=".csv,text/csv"/></label> :
          <div className="form-grid"><label className="field">Ticker<input name="ticker" required maxLength={20}/></label>
            <label className="field">Price date<input name="price_date" type="date" required max={today()} defaultValue={today()}/></label>
            <label className="field">Close in INR<input name="close_price" type="number" required step="any" min="0.00000001"/></label></div>}
        <ErrorNotice error={error}/><Button type="submit" disabled={busy}>Save reference prices</Button>
      </form>
    </Modal>
  </section>;
}

export function Help() {
  return <div className="bento">
    <Card title="Import guide"><div className="support-section"><p>Choose a broker format or map a generic CSV. Preview shows rejected rows before you confirm.</p>
      <Link href="/how-it-works" className="text-link">Read the import guide</Link><Link prefetch={false} href="/api/data/samples/generic" download className="text-link">Download the generic template</Link></div></Card>
    <Card title="Valuation and privacy"><div className="support-section"><p>Reference value uses the latest close on or before the valuation date. Cost basis is a moving weighted average. These figures are descriptive portfolio analytics.</p>
      <Link href="/privacy" className="text-link"><ShieldCheck size={16}/> Privacy policy</Link><Link href="/support" className="text-link">Product support</Link></div></Card>
  </div>;
}
