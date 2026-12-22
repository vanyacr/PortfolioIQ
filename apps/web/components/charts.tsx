"use client";

import { useId } from "react";
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, Pie, PieChart,
  ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { dateLabel, money, type Allocation, type History, type Workspace } from "@/lib/data";

const palette = ["#4d785b", "#7566a5", "#a45841", "#426b8f", "#887123", "#627a6f"];

export function ValueChart({ data, mini = false }: { data: History[]; mini?: boolean }) {
  const fill = useId();
  const rows = data.map((row) => ({ date: row.as_of, value: row.market_value === null ? null : Number(row.market_value),
    cost: Number(row.cost_basis) }));
  if (!rows.length) return <div className="chart-empty">Portfolio history appears after the first transaction.</div>;
  const chartLabel = `Portfolio value and remaining cost from ${dateLabel(data[0].as_of)} to ${dateLabel(data.at(-1)?.as_of)}.`;
  return <div className={`chart-box ${mini ? "chart-mini" : ""}`} role="img" aria-label={chartLabel}>
    <ResponsiveContainer width="100%" height="100%" minWidth={0} minHeight={0}>
      <AreaChart data={rows} margin={{ top: 12, right: mini ? 7 : 20, left: mini ? -30 : 4, bottom: 4 }}>
        <defs><linearGradient id={fill} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#85AE90" stopOpacity={0.35} /><stop offset="100%" stopColor="#E7F1E8" stopOpacity={0.15} />
        </linearGradient></defs>
        <CartesianGrid stroke="#e8eaed" vertical={false} />
        <XAxis dataKey="date" axisLine={false} tickLine={false} minTickGap={mini ? 35 : 55}
          tick={{ fill: "#5c6470", fontSize: 11 }} tickFormatter={(value) => dateLabel(value).split(" ").slice(1).join(" ")} />
        <YAxis width={mini ? 45 : 64} axisLine={false} tickLine={false} tick={{ fill: "#5c6470", fontSize: 11 }}
          tickFormatter={(value) => money(value, true)} hide={mini} />
        <Tooltip labelFormatter={(label) => dateLabel(String(label))} formatter={(value) => money(Number(value))}
          contentStyle={{ borderRadius: 12, borderColor: "#e8eaed" }} />
        <Area name="Remaining cost" type="monotone" dataKey="cost" fill="none" stroke="#7566a5" strokeDasharray="5 4"
          strokeWidth={1.6} isAnimationActive={false} />
        <Area name="Reference value" type="monotone" dataKey="value" stroke="#3e694d" fill={`url(#${fill})`}
          strokeWidth={2.5} isAnimationActive={false} connectNulls={false} />
      </AreaChart>
    </ResponsiveContainer>
  </div>;
}

export function AllocationChart({ data, mini = false }: { data: Allocation[]; mini?: boolean }) {
  const items = data.map((row) => ({ ...row, value: Number(row.cost_basis) })).filter((row) => row.value > 0).slice(0, 8);
  if (!items.length) return <div className="chart-empty">No open cost to allocate.</div>;
  const total = data.reduce((amount, row) => amount + Number(row.cost_basis), 0);
  const remaining = total - items.reduce((amount, row) => amount + row.value, 0);
  if (remaining > 0.005) items.push({ name: "Other", value: remaining, cost_basis: remaining });
  return <div className={`allocation-wrap ${mini ? "allocation-mini" : ""}`}>
    <div role="img" aria-label={`Cost allocation. Largest group: ${items[0].name}.`} className="donut-box">
      <ResponsiveContainer width="100%" height="100%" minWidth={0} minHeight={0}>
        <PieChart><Pie data={items} dataKey="value" nameKey="name" innerRadius="63%" outerRadius="94%" cornerRadius={4}
          paddingAngle={3} stroke="none" isAnimationActive={false}>
          {items.map((row, index) => <Cell key={row.name} fill={palette[index % palette.length]} />)}
        </Pie><Tooltip formatter={(value) => money(Number(value))} /></PieChart>
      </ResponsiveContainer>
    </div>
    <ul className="chart-legend">{items.slice(0, mini ? 3 : 9).map((row, index) => <li key={row.name}>
      <span style={{ background: palette[index % palette.length] }} /><b>{row.name}</b><small>{(row.value / total * 100).toFixed(1)}%</small>
    </li>)}</ul>
  </div>;
}

export function ActivityChart({ data }: { data: Workspace["activity"] }) {
  const rows = data.map((row) => ({ ...row, purchases: Number(row.purchases), proceeds: Number(row.proceeds) }));
  if (!rows.length) return <div className="chart-empty">No transactions during this period.</div>;
  return <div className="chart-box" role="img" aria-label="Monthly gross purchases and sale proceeds">
    <ResponsiveContainer width="100%" height="100%" minWidth={0} minHeight={0}>
      <BarChart data={rows} margin={{ top: 10, right: 15, bottom: 8 }}>
        <CartesianGrid stroke="#e8eaed" vertical={false} /><XAxis dataKey="month" minTickGap={35} tick={{ fill: "#5c6470", fontSize: 11 }} />
        <YAxis width={64} tick={{ fill: "#5c6470", fontSize: 11 }} tickFormatter={(value) => money(value, true)} />
        <Tooltip formatter={(value) => money(Number(value))} />
        <Bar name="Purchases" dataKey="purchases" fill={palette[0]} radius={[5, 5, 0, 0]} isAnimationActive={false} />
        <Bar name="Sales" dataKey="proceeds" fill={palette[1]} radius={[5, 5, 0, 0]} isAnimationActive={false} />
      </BarChart>
    </ResponsiveContainer>
  </div>;
}
