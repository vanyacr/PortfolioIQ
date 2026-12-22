# Financial calculations

Positions are grouped by portfolio, owner/account, source and ticker. Trades replay from earliest to latest, using the ledger sequence to resolve dates shared by multiple fills. The stored quantities, prices and fees are PostgreSQL numeric values. Python Decimal carries the running accounting state with precision 42. Recharts converts calculated results to display coordinates, and the CSV API exports numeric values directly.

## Moving weighted-average method

A buy increases quantity by the fill quantity and adds gross consideration plus buy fees to remaining cost. A sale removes the quantity and its pro rata share of open cost immediately before the sale. Realized P/L equals sale quantity × sale price minus sale fees minus removed cost. A fully closed position releases the entire remaining cost. An unsupported oversell fails validation.

For example, buy 10 shares at ₹100 with ₹20 in fees. Remaining cost is ₹1,020 and average cost is ₹102. Sell five shares at ₹150 with ₹5 in fees. Remove ₹510 in cost and realize ₹235. The remaining five shares cost ₹510. A dated ₹120 close would value them at ₹600 and imply ₹90 unrealized P/L.

Gross purchases exclude buy fees. The period start scopes gross purchases and realized P/L, while earlier trades still provide opening inventory and cost. The as-of date caps all trade and price dates. The latest eligible close is used for each ticker. Coverage counts open positions with an eligible close. If any selected position is unpriced, the aggregate reference value and unrealized P/L are unavailable. Quotes older than seven calendar days get a stale indicator.

Allocation uses remaining open cost. Largest ticker share rolls up a ticker across owners and portfolios. HHI is the sum of squared ticker shares on a 0–1 scale. The dashboard compares the largest ticker's share between the latest two chart dates. The largest recent trade ranks the latest eight trades by quantity × price. It is flagged as unusual when at least four trades are available and its gross value is at least three times their median. Open cost change is a difference between adjacent chart dates and includes purchases and sales.

Snapshots preserve aggregates at creation for a portfolio or the active consolidated scope. Replay calculations can change after backdated imports or edits. Monthly or quarterly history points are reconstructed from eligible trades and prices, with dates sampled for longer ranges. Snapshots are created manually.

The accounting model produces descriptive analytics. Corporate actions, transfers, splits, dividends, taxes, FX and short positions are outside its scope. The application presents no annualized or time-weighted return.
