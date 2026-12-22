# PortfolioIQ legacy Streamlit walkthrough

For the Next.js SaaS demonstration, use the [current user guide](USER_GUIDE.md).

Allow five to seven minutes for a demo.

1. **Start with Overview.** Launch `python -m streamlit run app.py` from the project directory and keep **Synthetic demo** selected. Point out the distinction between purchase consideration and remaining acquisition cost. Hover over the allocation chart and use an owner or sector filter. Clear the filters before moving on.
2. **Show how brokers disagree.** Open **Data Sources & Upload** and switch between Cedar, Harbor and Quartz. Compare date and number formats and point out the paise conversion. Download a synthetic feed and its matching template.
3. **Show the audit trail.** On **Data Quality & Governance**, explain that 294 records were processed across five files, including prices. Expand the quarantine, choose a trade run and reveal original fields as needed. Use **Trace a trade** to connect an accepted row to the CSV filename, digest and source line.
4. **Explain one position.** Open **Portfolio Holdings**. Pick a ticker and compare quantity, average price, open cost and dated reference price. In **Owner Analytics**, show that an owner can hold positions at more than one broker.
5. **Explain time.** Open **Historical Trends**. The synthetic June 2024 snapshot shows incomplete reference coverage. Try saving the latest demo date to see the duplicate protection. Pick a different date within the historical range to save another snapshot.
6. **Export evidence.** Use **Reports & Export** to download clean trades and rejected records. Compare the filename and source row with what the audit view displayed.
7. **Demonstrate a fresh import.** Switch to **Local workspace** and use the Cedar adapter to import the bundled synthetic Cedar CSV. Expect 51 accepted trades, five rejects and one duplicate on the first import into an empty workspace. Import the same file again to show zero newly accepted rows. Reference value initially appears unavailable. Upload the synthetic price feed to value the known Cedar tickers. Rows for securities outside that workspace's master are quarantined.

## Explain the implementation in code

| Follow the flow | File |
| --- | --- |
| Select a format and normalize its values | `src/ingestion/adapters.py`, `src/validation.py` |
| Insert a batch and quarantine row errors | `src/ingestion/pipeline.py` |
| Enforce relationships and pick eligible prices | `src/database.py` |
| Build moving-average positions and save a snapshot | `src/analytics.py` |
| Make the reports traceable and portable | `src/reporting.py` |
| Read the tests for edge cases | `tests/test_portfolioiq.py` |

For an interview, choose one case to explain from input to output. A backdated sell is a good example because it connects input order, inventory invariants, transactional writes and the quarantine UI.
