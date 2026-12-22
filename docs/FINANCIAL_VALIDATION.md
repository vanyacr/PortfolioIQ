# Financial validation

All amounts below are in INR. Buys add fees to cost. Sells deduct fees from proceeds. Cost pools are isolated by portfolio, owner, source and ticker. Trades replay in date and ledger sequence order.

| Event | Calculation | Result |
| --- | --- | --- |
| Buy 1.25 at 16, fee 0.50 | 1.25 × 16 + 0.50 | 20.50 cost |
| Buy 1.75 at 19.50, fee 0.875 | 1.75 × 19.50 + 0.875 | 35.00 added cost |
| Average after both buys | 55.50 ÷ 3 | 18.50 per share |
| Sell 0.50 at 22, fee 0.25 | (0.50 × 22 − 0.25) − (0.50 × 18.50) | 1.50 realized gain |
| Value the remaining quantity at a close of 20 | 2.50 × 18.50 and 2.50 × 20 | 46.25 cost, 50.00 value, 3.75 unrealized gain |
| Sell the remaining 2.50 at 17.50, fee 0.50 | (2.50 × 17.50 − 0.50) − 46.25 | 3.00 realized loss and zero open cost |
| Net realized result | 1.50 − 3.00 | 1.50 realized loss |

The regression supplies the rows out of order and includes two same-day buys. It verifies that a sell placed before the buys fails, a future quote cannot value an earlier position, and a period start retains opening cost while excluding earlier purchase activity.

- Two portfolios with 8.50 cost each sum to 17.00. A nine-day-old close values its marked position and triggers a stale indicator. Another unpriced position blocks aggregate value while leaving the priced owner’s value available.
- A quoted Indian-format fixture imports a fractional trade with eight decimal places. Date and numeric conventions are explicit to prevent silent reinterpretation.
- The integration suite covers edits and deletes, duplicate imports, safe import reversal, and refusal to reverse a purchase that supports a later sale.
- The renderer preserves paise above JavaScript’s safe integer range and checks the rounding boundary 1.005 → ₹1.01. Chart coordinates use display precision and are unsuitable for reconciliation.

PortfolioIQ supports descriptive INR equity analysis for buys and sells with fees. Corporate actions, transfers, taxes, dividends, FX and short positions are outside the current model. Use a transaction statement to reconstruct cost and enter dated closes to establish valuation coverage.
