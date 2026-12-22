"""Streamlit entry point for PortfolioIQ."""

from datetime import date
from html import escape

import streamlit as st

from src.analytics import filter_ledger, value_portfolio
from src.database import LATEST_PRICES_QUERY, TRANSACTION_QUERY, read_frame
from src.demo import open_workspace
from src.ingestion.adapters import ADAPTERS
from views import governance, portfolio
from views.presentation import STYLE

st.set_page_config(page_title="PortfolioIQ", page_icon="📊", layout="wide")

PAGES = {
    "Overview": ("Portfolio overview", "Holdings, allocation and performance across brokers."),
    "Data Sources & Upload": ("Data sources & upload", "Import broker transactions and dated reference prices."),
    "Data Quality & Governance": ("Data quality & governance", "Inspect source health, rejected rows and transaction lineage."),
    "Portfolio Holdings": ("Portfolio holdings", "Review open positions, acquisition cost and eligible reference prices."),
    "Owner Analytics": ("Owner analytics", "Compare holdings, investment flows and P/L across owners."),
    "Historical Trends": ("Historical trends", "Replay the ledger at past dates and preserve dated snapshots."),
    "Reports & Export": ("Reports & export", "Download clean transactions, portfolio analytics and governance reports."),
    "About & Data Dictionary": ("About & data dictionary", "Review the schema, calculation rules and provenance model."),
}


@st.cache_resource(show_spinner=False)
def workspace(mode):
    return open_workspace(mode)


def main():
    st.markdown(STYLE, unsafe_allow_html=True)
    st.sidebar.markdown("## PortfolioIQ")
    st.sidebar.caption("Multi-source portfolio intelligence")
    mode = st.sidebar.radio("Workspace", ["demo", "local"], horizontal=True,
                            format_func=lambda key: "Synthetic demo" if key == "demo" else "Local workspace")
    page = st.sidebar.radio("Navigation", list(PAGES), label_visibility="collapsed")
    with st.spinner("Opening the portfolio workspace…"):
        db = workspace(mode)
    today = date.today()
    with db.read() as connection:
        ledger = read_frame(connection, TRANSACTION_QUERY)
        last_price = connection.exec_driver_sql("SELECT MAX(price_date) FROM reference_prices").scalar()
        default_start = date.fromisoformat(ledger["transaction_date"].min()) if not ledger.empty else today
        last_trade = ledger["transaction_date"].max() if not ledger.empty else ""
        default_end = date.fromisoformat(max(last_trade, last_price or "")) if last_trade or last_price else today
        with st.sidebar.expander("Portfolio filters", expanded=True):
            owners = st.multiselect("Owners", sorted(ledger["owner"].unique()), key=f"owners_{mode}")
            sources = st.multiselect("Brokers", sorted(ledger["source"].unique()), key=f"brokers_{mode}",
                                     format_func=lambda code: ADAPTERS[code].name)
            sectors = st.multiselect("Sectors", sorted(ledger["sector"].unique()), key=f"sectors_{mode}")
            period = st.date_input("Reporting period", value=(default_start, default_end), min_value=date(1900, 1, 1),
                                   max_value=today, key=f"period_{mode}_{default_start}_{default_end}", format="YYYY-MM-DD")
            st.caption("The end date values holdings. The start date limits purchase and realized P/L activity.")
        start, end = (day.isoformat() for day in period) if len(period) == 2 else (
            default_start.isoformat(), default_end.isoformat(),
        )
        if len(period) != 2:
            st.sidebar.info("Choose both dates to apply the range.")
        latest_prices = read_frame(connection, LATEST_PRICES_QUERY, (end,))
        all_prices = None
        if page == "Historical Trends":
            all_prices = read_frame(connection, "SELECT * FROM reference_prices WHERE price_date <= ?", (end,))

    title, subtitle = PAGES[page]
    label = "Synthetic demo" if mode == "demo" else "Local workspace"
    st.markdown(
        f'<section class="portfolio-hero"><p class="scope">{label}</p>'
        f'<h1>{escape(title)}</h1><p class="subtitle">{escape(subtitle)}</p></section>',
        unsafe_allow_html=True,
    )
    selected = filter_ledger(ledger, owners=owners, sources=sources, sectors=sectors)
    selected = selected[selected["transaction_date"] <= end]
    if page in ("Overview", "Portfolio Holdings", "Owner Analytics", "Historical Trends", "Reports & Export"):
        st.caption(f"Period {start} to {end}  ·  INR")
    if page == "Data Sources & Upload":
        governance.sources(db, mode)
    elif page == "Data Quality & Governance":
        governance.quality(db, selected)
    elif page == "Historical Trends":
        portfolio.historical(db, selected, all_prices, start, end, mode)
    elif page == "About & Data Dictionary":
        governance.about()
    else:
        value = value_portfolio(selected, latest_prices, end, start)
        if page == "Overview":
            portfolio.overview(value, mode)
        elif page == "Portfolio Holdings":
            portfolio.holdings(value)
        elif page == "Owner Analytics":
            portfolio.owners(value)
        else:
            governance.reports(db, selected, value, mode, start, end)


if __name__ == "__main__":
    main()
