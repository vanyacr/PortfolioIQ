"use client";

import { useQuery } from "@tanstack/react-query";
import { Activity, CircleGauge, Layers3, PanelLeft, Wallet } from "lucide-react";
import { api, money, type Workspace } from "@/lib/data";
import { AllocationChart, ValueChart } from "./charts";
import { Skeleton } from "./ui";

export function HeroPreview() {
  const { data, isError } = useQuery({ queryKey: ["public-demo"], queryFn: () => api<Workspace>("/demo") });
  return <div className="preview-shell" aria-label="Synthetic portfolio dashboard preview">
    <div className="preview-window"><span /><span /><span /><small>portfolioiq / overview</small></div>
    <div className="preview-inner">
      <aside aria-hidden="true"><PanelLeft /><CircleGauge /><Wallet /><Layers3 /><Activity /></aside>
      <div className="preview-content">
        <div className="preview-title"><div><p>MY WORKSPACE</p><h2>Portfolio overview</h2></div><span>Synthetic data</span></div>
        {data ? <>
          <div className="preview-metrics">
            <div><span>Reference value</span><strong>{money(data.metrics.market_value, true)}</strong></div>
            <div><span>Remaining cost</span><strong>{money(data.metrics.cost_basis, true)}</strong></div>
            <div><span>Unrealized P/L</span><strong>{money(data.metrics.unrealized_pl, true)}</strong></div>
          </div>
          <div className="preview-charts">
            <div><h3>Portfolio history</h3><ValueChart data={data.history} mini /></div>
            <div><h3>Sector allocation</h3><AllocationChart data={data.allocations.sector} mini /></div>
          </div>
        </> : isError ? <p className="muted">Dashboard preview is temporarily unavailable.</p> : <Skeleton />}
      </div>
    </div>
  </div>;
}
