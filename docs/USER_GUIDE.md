# User guide

## Five-minute demonstration

1. **0:00–0:45 · Product introduction.** Open the homepage and click **Explore demo**. Explain that the dashboard preview and demo are both calculated from synthetic broker files.
2. **0:45–1:35 · Portfolio overview.** Read remaining cost and dated reference value. Change the portfolio selector, then clear it. Use **Ctrl/Cmd + K** to navigate to Holdings or find a ticker.
3. **1:35–2:35 · Import workflow.** Open **Data Imports**, choose Cedar, and click **Preview sample**. Explain the findings, then confirm a practice import. Show that it appears in Practice imports. Clear it with **Reset demo imports**.
4. **2:35–3:35 · Governance and history.** Open **Data Quality** to read the score and completeness. Inspect an import. Open **Historical Trends** to see as-of values and gaps where reference pricing was incomplete.
5. **3:35–4:30 · Reports.** Download consolidated holdings and open the printable summary. Point out the valuation date and pricing methodology.
6. **4:30–5:00 · Private workspace.** In a Supabase-configured staging instance, show onboarding and a portfolio with user-owned records. Summarize how RLS restricts other users and how manual reference inputs drive valuation.

## Use with your own data

Register, verify your email, and create your first portfolio. Create more portfolios with their own colour and icon. Owner labels organize positions across family members or brokerage accounts within your account.

In **Data Imports**, choose a destination, add CSV files, and review the detected formats. When the generic adapter is used, map the relevant headers and select the correct date and number formats. Validate the file before confirming. Existing duplicate fills and invalid rows are visible in the preview. Use **Data Quality** to inspect findings or attempt a safe reversal.

In **Transactions**, add or edit a trade and include any fees. Review source history before editing or deleting an imported trade. Changes that would leave an invalid chronological holding are refused.

In **Holdings**, add reference prices manually or upload a dated close CSV. Use those dates to distinguish up-to-date and stale records. Historical reports reconstruct the ledger as of the selected date, and **Save snapshot** stores those totals for later review.

In **Settings**, update your display name or delete your account. Deletion requires your current password and explicit confirmation. Export any information you want to retain first.
