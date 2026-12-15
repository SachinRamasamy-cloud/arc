# Infrastructure navigation and hourly spend

## Branch baseline
This branch starts at the last complete ARC v0.3.3 implementation (`29c1d1e`). It does not restore application code on main.

## Customer navigation
Eight collapsible groups: Overview, Infrastructure, Developer Services, Operations, Billing & Usage, Security, Settings, Resources. Existing route IDs and permission checks remain unchanged. Project/environment selection is saved per user/workspace session, and an explicitly invalid project/environment is rejected rather than substituted. Documentation opened from the portal remains in the shell.

## Infrastructure availability
Compute Nodes, Databases (managed SQL), and Object Storage (general-purpose buckets) are distinct from existing processing, Application Records and Processing Files. The new pages provide service descriptions, links to available features and an explicitly user-entered quote planner. Provisioning, credentials, live inventory and provider prices are **not** implemented. No dummy resource records or charges are created.

## Hourly spend
The finance-authorized GET /api/console/v1/workspaces/{wid}/usage/hourly endpoint reads the existing UsageEvent ledger with workspace and environment filters. It returns 1–168 UTC settlement-hour buckets, including zero buckets and a partial current hour, grouped by service and historical price version. It does not rewrite charges, debit balances or call providers. Existing composite usage index supports the filtered range; no schema migration is necessary.

Current-rate estimates use the existing server-supplied price catalogue: processing by step and billed KiB, records by 1,000 operations, verified retention by decimal GB-month (720 hours). Estimates are unrounded, not invoices. Previously settled usage is never repriced. Test credits have no cash value. Live indicative credit-pack equivalent is not actual cash paid or an extra charge. Infrastructure rates are unavailable until providers and approved commercial pricing exist.

## Next provider integration gates
Choose providers and regions, verify live quote API and currency, define resource state machine and idempotent requests, add encrypted secret references and tenant-scoped resource inventory migrations/indexes, reconcile provider status and usage, implement quotas/reservations and versioned prices, test failure/retry/termination, and qualify provider sandbox before enabling create buttons. Never expose provider secrets or claim provisioning without confirmation.

## Validation commands
```bash
npm test
npm run typecheck
npm run build
cd backend
python -m pytest modules/metering/tests/test_hourly.py
```
Run browser and authenticated API tests against a local deployment before release. The new infrastructure screens are not a production cloud service.
