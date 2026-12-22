"""Shared layout, formatting and accessible chart defaults."""

import pandas as pd
import streamlit as st

STYLE = """
<style>
    .portfolio-hero {
        color: #EDF4FF; padding: 1.85rem 2rem 1.65rem; border: 1px solid #324B67;
        background: radial-gradient(ellipse at 95% 8%, #164C55 0%, transparent 57%),
                    linear-gradient(118deg, #162743 0%, #101A30 68%);
        border-radius: 1.1rem; margin-bottom: .45rem;
    }
    .portfolio-hero .scope {
        color: #8CEBD7; margin: 0 0 .4rem; font-size: .74rem; font-weight: 700;
        text-transform: uppercase; letter-spacing: .12em;
    }
    .portfolio-hero h1 {
        margin: 0; padding: 0; font-size: clamp(1.75rem, 4vw, 2.75rem); letter-spacing: -.04em;
        line-height: 1.2; color: #EDF4FF;
    }
    .portfolio-hero .subtitle {margin: .65rem 0 0; color: #CBDAED; font-size: .98rem;}
    @media (max-width: 760px) {
        .portfolio-hero {padding: 1.25rem;}
    }
</style>
"""

MONEY_COLUMNS = {
    "average_cost", "cost_basis", "gross_purchases", "market_value", "reference_price",
    "realized_pl", "unrealized_pl",
}


def currency(value):
    if value is None or pd.isna(value):
        return "Unavailable"
    sign = "−" if value < 0 else ""
    return f"{sign}₹{abs(value):,.2f}"


def table(frame, *, alt, height=320):
    config = {
        column: st.column_config.NumberColumn(column.replace("_", " ").title(), format="₹ %.2f")
        for column in MONEY_COLUMNS & set(frame.columns)
    }
    for column in {"allocation_pct", "quality_score_pct", "completeness_pct"} & set(frame.columns):
        config[column] = st.column_config.NumberColumn(column.replace("_", " ").title(), format="%.1f%%")
    for column in set(frame.columns) - set(config):
        config[column] = column.replace("_", " ").title()
    st.dataframe(frame, hide_index=True, width="stretch", height=height, column_config=config, alt=alt)


def chart(figure, key, *, alt, height=330):
    figure.update_layout(
        height=height, margin=dict(l=14, r=12, t=12, b=14), hoverlabel=dict(namelength=-1),
        legend_title_text="", paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
    )
    st.plotly_chart(figure, key=key, width="stretch", config={"displaylogo": False, "responsive": True}, alt=alt)


def metric_cards(metrics):
    grid = st.grid(5, min_column_width=168)
    fields = (
        ("Invested capital", "gross_purchases", "Total buy consideration during the selected period, before sales."),
        ("Open cost basis", "cost_basis", "Remaining cost after sales, including opening positions before the period."),
        ("Reference value", "market_value", "As-of quantity × latest eligible close, with complete price coverage."),
        ("Realized P/L", "realized_pl", "Sale proceeds less moving weighted-average cost during the selected period."),
        ("Unrealized P/L", "unrealized_pl", "Reference value less open cost basis, with complete price coverage."),
    )
    for label, field, help_text in fields:
        grid.metric(label, currency(metrics[field]), help=help_text, border=True)
