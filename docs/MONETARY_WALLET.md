# Monetary wallet

New workspaces use USD by default. A verified Stripe Checkout payment of 1000 cents grants exactly $10.00. Sandbox funds are simulated and independent. No subscription or credit pack is needed.

Public monetary values use integer microUSD; the existing ledger persists 100-microUSD quanta ($0.0001) to preserve historical schema and arithmetic. Existing development prices are unchanged economically and remain preview-only until approved. Migration 0006 marks only empty, financially unused live wallets automatically; other historical live wallets require reconciliation. Do not blindly relabel historic credits as dollars. Keep legacy billing mode disabled for new installations.

Settings → Wallet & usage shows current balance, reservations, verified deposits, settled spend by UTC month/day/product/project. Billing provides top-ups and payment history; Hourly Spend distinguishes actual settled costs from estimates. Infrastructure planning reservations are not charges. Storage is periodically settled, and shortfalls remain visible; retention costs are not fully reserved in advance.

Configure Stripe keys and webhook, approve actual prices and enable live mode only after reviewing tax, refunds and payment handling. Refund/dispute events freeze the wallet for review; no automatic refund debit is implemented. No tax or discount is configured for top-ups. Top-up defaults are $1–$1,000.

References: https://docs.stripe.com/api/checkout/sessions/create and https://docs.stripe.com/checkout/fulfillment .
