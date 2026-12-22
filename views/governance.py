"""Broker uploads, audit review and report downloads."""

from io import StringIO
import csv
from pathlib import Path

import streamlit as st
from sqlalchemy.exc import SQLAlchemyError

from src.analytics import SNAPSHOT_QUERY, owner_breakdown
from src.demo import PRICE_FILE, SAMPLE_DIR, trade_filename
from src.ingestion.adapters import ADAPTERS, PRICE_FIELDS
from src.ingestion.pipeline import ingest_prices, ingest_transactions
from src.reporting import FINDINGS_QUERY, FRESHNESS_QUERY, MISSING_FIELDS_QUERY, RUN_QUERY, export_csv, quality_report
from src.validation import InputError
from views.presentation import table


def _template(headers, delimiter):
    buffer = StringIO(newline="")
    csv.writer(buffer, delimiter=delimiter, lineterminator="\n").writerow(headers)
    return buffer.getvalue()


def _upload(db, form_key, loader):
    with st.form(form_key, border=False):
        upload = st.file_uploader("Choose a UTF-8 CSV", type=["csv"])
        submit = st.form_submit_button("Validate and import", type="primary")
    flash_key = f"{form_key}_result"
    if flash_key in st.session_state:
        result = st.session_state.pop(flash_key)
        summary = (f"Run {result['run_id']} · {result['accepted']} accepted · "
                   f"{result['rejected']} rejected · {result['duplicates']} duplicates")
        if result["rejected"]:
            st.warning(summary)
        else:
            st.success(summary)
    if submit:
        if upload is None:
            st.warning("Choose a CSV file first.")
            return
        try:
            with st.spinner("Validating records and committing the audit trail…"):
                st.session_state[flash_key] = loader(db, upload.getvalue(), upload.name)
            st.rerun()
        except InputError as error:
            st.error(str(error))
        except SQLAlchemyError:
            st.error("The database could not complete the import. No part of this batch was saved.")


def sources(db, mode):
    if mode == "demo":
        st.info("Four synthetic broker feeds and dated synthetic closes are loaded. Switch to Local workspace to import your own CSVs.")
    broker, prices = st.tabs(["Broker transactions", "Reference prices"])
    with broker:
        source = st.selectbox("Broker adapter", list(ADAPTERS), format_func=lambda code: ADAPTERS[code].name)
        adapter = ADAPTERS[source]
        st.caption(f"Delimiter `{adapter.delimiter}` · Date `{adapter.date_format}` · "
                   f"Decimal `{adapter.decimal}` · Sides {', '.join(adapter.sides)} · Currency INR")
        if source == "quartz":
            st.caption("Quartz price_paise uses paise. The adapter divides each value by 100.")
        headers = list(adapter.fields.values())
        st.code(_template(headers, adapter.delimiter).strip(), language=None)
        template_slot, sample_slot = st.columns(2)
        template_slot.download_button("Download broker CSV template", _template(headers, adapter.delimiter),
                                      f"{source}_template.csv", "text/csv")
        filename = trade_filename(source)
        sample_slot.download_button("Download synthetic broker CSV", (SAMPLE_DIR / filename).read_bytes(),
                                    filename, "text/csv")
        if mode == "local":
            _upload(db, f"upload_broker_{source}",
                    lambda database, payload, name: ingest_transactions(database, payload, source, name))
    with prices:
        st.caption("Use ISO dates and an INR close. Import a valid trade for each ticker before importing prices.")
        st.code(_template(PRICE_FIELDS, ",").strip(), language=None)
        template_slot, sample_slot = st.columns(2)
        template_slot.download_button("Download price CSV template", _template(PRICE_FIELDS, ","),
                                      "reference_prices_template.csv", "text/csv")
        sample_slot.download_button("Download synthetic prices", (SAMPLE_DIR / PRICE_FILE).read_bytes(),
                                    PRICE_FILE, "text/csv")
        if mode == "local":
            _upload(db, "upload_prices", ingest_prices)
    with st.expander("Import behavior"):
        st.markdown(
            "Files must be UTF-8 and contain at most 5 MiB or 25,000 records. Required values are "
            "validated by row. The source trade ID is optional. Distinct IDs preserve identical fills. "
            "Repeated identical IDs or normalized fingerprints count as duplicates. Conflicts, invalid rows, "
            "and oversells go to quarantine. A structurally unreadable file is refused before a run starts."
        )


def quality(db, ledger):
    runs = db.frame(RUN_QUERY)
    if runs.empty:
        st.info("Import a CSV to see run history, validation results and data freshness.")
        return
    totals = runs[["processed", "accepted", "rejected", "duplicates", "missing_rows"]].sum()
    processed = int(totals["processed"])
    columns = st.columns(4)
    for column, name in zip(columns, ("processed", "accepted", "rejected", "duplicates")):
        column.metric(name.title(), f"{totals[name]:,}", border=True)
    left, middle, right = st.columns(3)
    left.metric("Quality score", f"{totals['accepted'] / processed:.1%}", help="Accepted ÷ processed. Reimports lower this run-based score.", border=True)
    middle.metric("Completeness", f"{1 - totals['missing_rows'] / processed:.1%}", help="Rows without missing required fields ÷ processed.", border=True)
    right.metric("Rows missing required values", f"{totals['missing_rows']:,}", border=True)
    st.caption("Metrics cover the active workspace. Import freshness and the latest accepted record date are reported separately.")
    st.subheader("Validation and freshness by source")
    summary = quality_report(runs).merge(db.frame(FRESHNESS_QUERY), how="left", on=["source", "kind"])
    table(summary, alt="Accepted, rejected and duplicate counts with completeness and freshness by source.", height=225)
    st.subheader("Ingestion history")
    table(runs, alt="Import history with file hashes, timestamps and outcome counts.", height=300)
    with st.expander("Missing values by field"):
        missing = db.frame(MISSING_FIELDS_QUERY)
        if missing.empty:
            st.caption("No missing required fields were found.")
        else:
            table(missing, alt="Missing required values grouped by source and canonical field.", height=200)
    with st.expander("Quarantine and duplicate findings"):
        findings = db.frame(FINDINGS_QUERY)
        run_ids = [int(run_id) for run_id in runs["run_id"]]
        selected_run = st.selectbox("Run", [None, *run_ids],
                                    format_func=lambda key: "All runs" if key is None else f"Run {key}")
        if selected_run is not None:
            findings = findings[findings["run_id"] == selected_run]
        if findings.empty:
            st.caption("This selection has no quarantined or duplicate records.")
        else:
            show_raw = st.checkbox("Show original CSV fields")
            table(findings if show_raw else findings.drop(columns="raw_json"),
                  alt="Quarantined and duplicate CSV records with source row and validation reason.", height=320)
    st.subheader("Trace a trade")
    if ledger.empty:
        st.caption("No accepted transactions match the active filters and end date.")
        return
    options = ledger.set_index("ledger_id")
    selected_trade = st.selectbox(
        "Accepted trade",
        options.index.tolist(),
        index=None,
        placeholder="Search by ticker, date, broker or transaction ID",
        format_func=lambda key: (
            f"{options.at[key, 'transaction_date']} · {options.at[key, 'ticker']} · "
            f"{options.at[key, 'source']} · {str(options.at[key, 'transaction_id'])[:24]}"
        ),
    )
    if selected_trade is not None:
        subset = ["transaction_id", "external_id", "source", "ticker", "run_id", "source_row", "filename", "file_sha256", "ingested_at"]
        table(options.loc[[selected_trade], subset], alt="File, hash, import run and row backing the selected trade.", height=100)


def reports(db, ledger, valuation, mode, start, end):
    selected = ledger[ledger["transaction_date"] >= start]
    st.caption("The clean dataset includes trades inside the selected period. Holdings and owner reports use opening balances and period activity.")
    runs = db.frame(RUN_QUERY)
    findings = db.frame(FINDINGS_QUERY)
    quality_data = quality_report(runs).merge(db.frame(FRESHNESS_QUERY), how="left", on=["source", "kind"])
    downloads = (
        ("Consolidated clean dataset", "clean_transactions", selected, "Selected trades with source lineage and canonical fields"),
        ("Portfolio holdings", "holdings", valuation.holdings, "Open positions grouped by owner, broker and ticker"),
        ("Owner analytics", "owner_analytics", owner_breakdown(valuation), "Cost, valuation, price coverage and realized P/L"),
        ("Historical snapshots", "snapshots", db.frame(SNAPSHOT_QUERY), "Saved snapshots for the entire workspace"),
        ("Rejected records", "rejected_records", findings[findings["disposition"] == "rejected"], "Workspace quarantine with original CSV fields"),
        ("Data quality", "data_quality", quality_data, "Workspace validation, score, completeness and freshness by source"),
    )
    for start_index in range(0, len(downloads), 2):
        for column, (label, slug, frame, description) in zip(st.columns(2), downloads[start_index:start_index + 2]):
            with column.container(border=True):
                st.subheader(label)
                st.caption(f"{description} · {len(frame):,} rows")
                st.download_button("Download CSV", export_csv(frame), f"portfolioiq_{mode}_{slug}_{end}.csv",
                                   "text/csv", key=f"export_{slug}")


def about():
    st.markdown(
        "PortfolioIQ consolidates four broker formats into an auditable INR ledger and values positions "
        "against dated reference CSVs. All sample trades, owners and prices are synthetic."
    )
    for title, filename in (
        ("Data dictionary", "DATA_DICTIONARY.md"),
        ("Architecture and valuation methodology", "ARCHITECTURE.md"),
    ):
        path = Path(__file__).resolve().parents[1] / "docs" / filename
        with st.expander(title, expanded=filename == "DATA_DICTIONARY.md"):
            st.markdown(path.read_text(encoding="utf-8"))
