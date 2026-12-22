export type Money = string | number | null;
export type Portfolio = { id: string; name: string; color: string; icon: string; archived_at: string | null };
export type Fields = {
  owner: string; source: string; ticker: string; company: string; sector: string;
  transaction_type: "BUY" | "SELL"; quantity: string; unit_price: string; fees: string;
  transaction_date: string; currency: "INR";
};
export type Trade = Fields & {
  id: string; portfolio_id: string; portfolio_name: string; run_id?: string; source_row?: number;
  filename?: string; sha256?: string; external_id?: string; ingestion_at?: string;
};
export type Holding = {
  owner: string; source: string; ticker: string; company: string; sector: string;
  portfolio_name: string; portfolio_id: string; quantity: Money; average_cost: Money; reference_price: Money;
  cost_basis: Money; market_value: Money; unrealized_pl: Money; allocation_pct: Money;
  price_date: string | null; price_age_days: number | null;
};
export type Metrics = {
  gross_purchases: Money; cost_basis: Money; market_value: Money; realized_pl: Money; unrealized_pl: Money;
  holdings_count: number; portfolio_count: number; priced_count: number; stale_count: number; hhi: number;
  largest_ticker_pct: number;
};
export type History = Pick<Metrics, "cost_basis" | "market_value" | "realized_pl" | "largest_ticker_pct"> &
  { as_of: string; largest_ticker: string | null };
export type Run = {
  id: string; portfolio_id: string; filename: string; source: string; created_at: string;
  reversed_at: string | null; processed: number; accepted: number; rejected: number; duplicates: number; missing: number;
};
export type Finding = {
  id?: string; run_id?: string; filename?: string; source?: string; source_row: number;
  disposition: string; code: string; message: string; missing_fields: string[];
};
export type Quality = {
  runs: Run[]; errors: Finding[]; categories: Record<string, number>; fields: Record<string, number>;
  sources: (Pick<Run, "source" | "processed" | "accepted" | "rejected" | "duplicates" | "missing">
    & { latest: string; quality_pct: number; completeness_pct: number })[];
};
export type Allocation = { name: string; cost_basis: Money };
export type Owner = Pick<Metrics, "cost_basis" | "realized_pl" | "gross_purchases" | "market_value" | "unrealized_pl"> & { owner: string };
export type Price = { ticker: string; price_date: string; close_price: Money; origin?: string; filename?: string };
export type Snapshot = { id: string; as_of: string; created_at: string; portfolio_id: string | null; metrics: Metrics };
export type Workspace = {
  as_of: string; currency: string; metrics: Metrics; demo: boolean; history: History[]; holdings: Holding[];
  allocations: Record<"ticker" | "sector" | "portfolio_name" | "source", Allocation[]>;
  activity: { month: string; purchases: Money; proceeds: Money }[]; owners: Owner[]; portfolios: Portfolio[];
  recent: Trade[]; runs: Run[]; snapshots: Snapshot[]; last_trade_date: string | null;
  filters: Record<"owner" | "source" | "sector", string[]>;
};
export type Profile = { display_name: string; purpose: "personal" | "family" | "multiple"; currency: "INR"; market: "India" };
export type Filters = { portfolio_id: string; owner: string; source: string; sector: string; start: string; as_of: string };

export class DataError extends Error {
  constructor(message: string, readonly status: number, readonly fields?: { field: string; message: string }[]) {
    super(message);
  }
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`/api/data${path}`, { cache: "no-store", ...init });
  const data = await response.json();
  if (!response.ok) throw new DataError(data.detail || "Something went wrong. Please try again.", response.status, data.fields);
  return data as T;
}

export function jsonRequest(method: string, data: unknown): RequestInit {
  return { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) };
}

export function queryString(values: Record<string, string | number | undefined>) {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(values)) if (value !== undefined && value !== "") params.set(key, String(value));
  return params.size ? `?${params}` : "";
}

const inr = new Intl.NumberFormat("en-IN", {
  style: "currency", currency: "INR", minimumFractionDigits: 2, maximumFractionDigits: 2,
});
const shortInr = new Intl.NumberFormat("en-IN", {
  style: "currency", currency: "INR", notation: "compact", maximumFractionDigits: 2,
});
export const money = (amount: Money, compact = false) => {
  if (amount === null || amount === undefined) return "Unavailable";
  // Intl accepts decimal strings without first rounding them to a binary Number.
  const format = (compact ? shortInr : inr).format as (input: string | number) => string;
  return format(amount);
};
export const count = (amount: number) => amount.toLocaleString("en-IN");
export const dateLabel = (raw: string | null | undefined) => raw
  ? new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" })
    .format(new Date(raw.length === 10 ? `${raw}T00:00:00Z` : raw)) : "—";
export const today = () => new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);
