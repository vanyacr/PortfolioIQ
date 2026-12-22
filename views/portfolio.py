"""Portfolio, owner and as-of history views."""

import pandas as pd
import plotly.express as px
import streamlit as st

from src.analytics import allocation, history, owner_breakdown, save_snapshot, SNAPSHOT_QUERY
from views.presentation import chart, metric_cards, table


def _allocation_chart(valuation, dimension, key):
    data = allocation(valuation, dimension)
    data = data[data["cost_basis"] > 0]
    if data.empty:
        st.info("No open cost basis in this selection.")
        return
    label = dimension.title()
    figure = px.bar(
        data.sort_values("cost_basis"), x="cost_basis", y=dimension, orientation="h",
        custom_data=["allocation_pct"], labels={"cost_basis": "Open cost basis (INR)", dimension: label},
    )
    figure.update_traces(hovertemplate="%{y}<br>₹%{x:,.2f}<br>%{customdata[0]:.1f}%<extra></extra>")
    chart(figure, key, alt=f"Open cost basis ranked by {dimension}. "
          f"{data.iloc[0][dimension]} has the largest share at {data.iloc[0]['allocation_pct']:.1f}%.")


def overview(valuation, mode):
    metrics = valuation.metrics
    if not metrics["transaction_count"]:
        st.info("No trades match this selection. Change the filters or import a broker CSV in Data Sources & Upload.")
        return
    metric_cards(metrics)
    left, right = st.columns([1.3, 1])
    with left.container(border=True):
        st.subheader("Stock allocation")
        st.caption("Remaining acquisition cost by ticker")
        _allocation_chart(valuation, "ticker", "overview_stock")
    with right.container(border=True):
        st.subheader("Sector allocation")
        st.caption("Share of remaining acquisition cost")
        sectors = allocation(valuation, "sector")
        sectors = sectors[sectors["cost_basis"] > 0]
        if sectors.empty:
            st.info("No open sectors in this selection.")
        else:
            figure = px.pie(sectors, values="cost_basis", names="sector", hole=.62)
            figure.update_traces(textinfo="percent", hovertemplate="%{label}<br>₹%{value:,.2f}<br>%{percent}<extra></extra>")
            chart(figure, "overview_sector", alt=f"{sectors.iloc[0]['sector']} is the largest sector "
                  f"at {sectors.iloc[0]['allocation_pct']:.1f}% of open cost.")
    left, right = st.columns([1.3, 1])
    with left.container(border=True):
        st.subheader("Broker exposure")
        sources = allocation(valuation, "source").rename(columns={"source": "broker"})
        table(sources, alt="Broker exposure, purchase totals and realized profit or loss.", height=205)
    with right.container(border=True):
        st.subheader("Concentration and price coverage")
        a, b, c = st.columns(3)
        a.metric("Largest ticker", f"{metrics['top_stock_weight']:.1%}")
        b.metric("HHI", f"{metrics['concentration_hhi']:.3f}", help="Sum of squared ticker cost shares on a scale from 0 to 1.")
        c.metric("Priced positions", f"{metrics['priced_positions']} / {metrics['open_positions']}")
        if metrics["market_value"] is None:
            st.caption("At least one open position lacks an eligible price.")
        elif mode == "demo":
            st.caption("Valuation uses synthetic historical prices.")
        else:
            st.caption("Valuation uses uploaded dated reference prices.")


def holdings(valuation):
    if valuation.holdings.empty:
        st.info("There are no open positions for the selected filters and as-of date.")
        return
    data = valuation.holdings
    st.caption("A position groups trades by owner, broker and ticker. Price run and row identify the uploaded price record.")
    table(data, alt="Open position quantities, average costs and reference price lineage.", height=450)
    st.subheader("Cost basis and valuation by ticker")
    rolled = allocation(valuation, "ticker")
    priced = data.groupby("ticker")["market_value"].agg(["count", "size", "sum"])
    rolled["market_value"] = rolled["ticker"].map(priced["sum"].where(priced["count"] == priced["size"]))
    table(rolled[["ticker", "cost_basis", "market_value", "allocation_pct", "realized_pl"]],
          alt="Exposure and valuation summed by ticker.", height=300)


def owners(valuation):
    data = owner_breakdown(valuation)
    if data.empty:
        st.info("Import trades or broaden the filters to see owner analytics.")
        return
    with st.container(border=True):
        st.subheader("Open cost basis by owner")
        _allocation_chart(valuation, "owner", "owner_cost")
    st.subheader("Owner balances and performance")
    table(data, alt="Owner balances, realized and unrealized profit or loss and reference price coverage.")


def historical(db, ledger, prices, start, end, mode):
    if ledger.empty:
        st.info("Historical trends need transactions within the active owner, broker and sector selection.")
    else:
        # Sample weekly, monthly or quarterly according to the selected span.
        duration = (pd.Timestamp(end) - pd.Timestamp(start)).days
        frequency = "W" if duration <= 90 else "ME" if duration <= 1100 else "QE"
        checkpoints = pd.date_range(start, end, freq=frequency).strftime("%Y-%m-%d").tolist()
        if len(checkpoints) > 48:
            step = (len(checkpoints) + 47) // 48
            checkpoints = checkpoints[::step]
        trend = history(ledger, prices, [start, *checkpoints, end])
        trend["as_of"] = pd.to_datetime(trend["as_of"])
        trend["market_value"] = pd.to_numeric(trend["market_value"])
        plot_data = trend.rename(columns={"cost_basis": "Open cost basis", "market_value": "Reference value",
                                          "realized_pl": "Cumulative realized P/L"})
        st.caption("Trends replay the selected ledger through each date. A reference value appears when all open positions have eligible prices.")
        with st.container(border=True):
            lines = px.line(
                plot_data, x="as_of", y=["Open cost basis", "Reference value", "Cumulative realized P/L"],
                markers=True, labels={"as_of": "As of", "value": "INR"},
            )
            lines.update_traces(connectgaps=False, hovertemplate="%{x|%d %b %Y}<br>₹%{y:,.2f}")
            chart(lines, "historical_lines", alt="Changes in open cost, reference value and cumulative realized profit or loss. "
                  "Gaps indicate incomplete price coverage.", height=380)

    st.subheader("Saved snapshots")
    st.caption("Snapshots cover the whole workspace. Each date is saved once and retains the original totals and input run watermarks.")
    if st.button("Save snapshot for " + end, type="primary"):
        try:
            if save_snapshot(db, end, "synthetic_demo" if mode == "demo" else "user_created"):
                st.success("Snapshot saved.")
            else:
                st.info("A snapshot already exists for this date.")
        except ValueError as error:
            st.warning(str(error))
    snapshots = db.frame(SNAPSHOT_QUERY)
    if snapshots.empty:
        st.info("Save a snapshot after importing trades to start the archive.")
    else:
        table(snapshots, alt="Saved as-of portfolio totals, origin and input run watermarks.")
