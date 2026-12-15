# Internal infrastructure allocation and cost preparation

## Scope
This branch builds a durable, user-triggered control-plane workflow before provider integration. A reservation is **not** a running server, actual database, bucket, deployment, capacity purchase or financial hold. Provider APIs, IPs, SSH, DNS, secrets, application execution and external connections are intentionally disabled. Existing ARC processing, file and application-record APIs keep their existing behavior.

## Customer workflow
1. Choose a project and test/live planning environment.
2. Open Billing & Usage → Infrastructure Cost & Budget and configure a USD/hour planning cap (owner/admin only).
3. Open Infrastructure → Resource Inventory or a resource-specific page. Enter name, units, provider/region labels, profile and independently obtained all-in USD per-unit hourly quote.
4. Review the quote and confirm. One transaction writes an allocation batch and immutable resource lines; the cap is checked on the server. The UI shows Reserved / Not provisioned.
5. Alternatively save an Infrastructure Canvas blueprint, then Applications → Deployment Requests → choose revision → review allocation. Every node needs a quote. Revisions are referenced, not mutated; duplicate active batches for the same revision are rejected.
6. Release individual reservations from inventory. Released lines remain in history and their budget headroom is immediately available. There is no actual stop/delete operation. A project with outstanding reservations cannot be archived.

## Data model and boundaries
- infrastructure_budgets: project/environment unique cap with optimistic version.
- infrastructure_allocations: scoped idempotency key, immutable fingerprint, optional blueprint revision, timestamp.
- infrastructure_allocation_items: ordinal, type, typed spec snapshot, integer quote and units, optional release timestamp.
- Writes require both build and finance permissions; reads are tenant/project/environment scoped, cost forecast requires finance. Existing CSRF and rate limits apply. Project-row writes serialize budget and allocation changes. Scoped uniqueness prevents duplicate reservation replay. Same key + changed payload returns conflict. Maximum 768 active units and 1000 batches per project/environment. No deletion of populated migration history.
- Metadata export includes planning records. Audit logs record create/release and cap changes. The quote is a customer-entered planning assumption or blueprint quote, not provider catalogue data; a rate fingerprint identifies the exact snapshot. Do not enter secrets in labels/profile.
- No provider credentials, wallet holds, usage events, invoices or Stripe calls are created. Actual ARC infrastructure charges recorded by this feature are zero; external spend is unknown.

## Cost math
All quote calculations use integer USD microdollars. Reserved hourly total = sum(active units × immutable per-unit quote). 30-day continuous estimate = hourly × 720. Historical modeled exposure for each UTC hour = sum(rate × units × overlap seconds) / 3600, clipped at release and the report timestamp. Internal exact totals are microdollar-seconds; aggregate serialized as a decimal string. The client rounds for display only. This is a planning model, not a billing settlement. Storage, egress, requests, taxes and discounts must be included in the entered all-in quote if desired. No live rate sync or automatic cash conversion is claimed.

## API (console only)
Base /api/console/v1/projects/{pid}/infrastructure; environment query defaults to test.
- GET /allocations: kind, active_only, limit, offset.
- POST /allocations: key, items (1–24), confirmed:true.
- POST /allocations/from-blueprint: key, revision, confirmed:true.
- POST /allocations/{item_id}/release: idempotent release.
- GET /forecast: hours=1–168, quote totals, cap and history.
- PUT /budget: hourly_cap_microusd, expected_version.

## Migration and tests
From the repository root with configured development database:
```bash
python -m alembic -c backend/alembic.ini upgrade head
cd backend
python -m pytest modules/infrastructure_twin/tests/test_planning.py tests/test_infrastructure_allocations.py
cd ..
npm test
npm run typecheck
npm run build
```
The allocation service and migration were exercised on isolated SQLite with minimal project/workspace fixtures, using the exact new model, domain and service sources; full application/authorization fixtures, PostgreSQL and browser still need execution. The separate API integration test is included but not claimed passed. Existing historical source is not restored on main.

## Future live resource integration
Provider connection + signed quotes, inventory/provider ID mapping, validated resource-specific configuration, durable outbox/leases, provider idempotency and reconciliation, security-reviewed credentials, actual provisioning state, metering/settlement and invoice integration are release gates. Never turn a planning reservation into a billable interval without independently confirmed provider lifecycle evidence and approved pricing. Blueprint dependency edges are not network policies. Application records remain planning-only, not container deployments.
