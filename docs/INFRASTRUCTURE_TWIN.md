# Infrastructure Twin — executable planning foundation

## Branch scope
Continues feat/infrastructure-navigation-billing. No application source is restored on main. This is a simulation-first vertical slice, not live cloud provisioning.

## Architecture
The portal's Architecture group contains Infrastructure Canvas, Simulator & Failure Lab, Capacity Optimizer, and Architecture Versions. Canvas resource types: compute, GPU, database, cache, object storage, load balancer and worker. The shared JSON blueprint defines resource IDs, replicas, modeled service times, optional entered USD quote per replica-hour (integer microdollars), positions and directed dependencies. No provider credentials belong in it. Import/export use the same contract. There is one entry, a connected DAG, 1–24 resources, at most 128 distinct edges, and 1–32 replicas per resource.

The customer API owns validation and all calculations. Project authorization, workspace ID and environment scope are checked before reads and mutations. The new migration adds immutable revisions with a unique (project, environment, revision) index. Writes lock the project row and reject stale expected revisions. The 100-revision limit fails explicitly; no silent pruning. Restoring history creates a new revision. Workspace metadata export includes saved graphs. Existing billing and native processing are unchanged.

## Model and constraints
Discrete-event, deterministic FIFO queues with fixed service times and evenly spaced arrivals. Each request visits every graph resource once; branches run independently, join awaits all parents. Reports completed/blocked requests, nearest-rank p95, mean, maximum queue wait, utilization over total experiment makespan, and configured hourly quote. A simulated lost replica remains unavailable throughout the experiment. If any mandatory resource loses all capacity, the model reports all requests blocked. No live fault injection, cache hit model, conditional routing, network delay, retry, stochastic service times, or provider SLA inference. Cost remains provisioned cost during simulated failure. Unknown quotes return unknown cost; sample rates are hypothetical. Actual spend remains in Hourly Spend.

Optimizer evaluates baseline and one replica increment/decrement at one resource, respecting quoted hourly budget and p95 limit. Feasible results minimize quote, then p95; baseline wins exact ties. Missing quotes fail closed; no feasible neighbor is not a global infeasibility proof. Recommendation applies to the draft only. Server bounds simulation to 1000 requests and optimization to 500 requests, with workspace rate limits.

## API
- GET /api/console/v1/projects/{pid}/infrastructure/blueprints?environment=test
- POST same path: {graph, expected_revision}
- POST /api/console/v1/projects/{pid}/infrastructure/simulate: {graph, scenario}
- POST /api/console/v1/projects/{pid}/infrastructure/optimize: {graph, scenario, constraints}

All POSTs use the existing CSRF and session middleware. Simulation and optimization require build permission, are read-only regarding the infrastructure and wallet, and use no network/provider calls. Test and live are separate planning namespaces, not deployment authorization.

## Run and verify
Apply migration from the repository root using the configured local database:
```bash
python -m alembic -c backend/alembic.ini upgrade head
cd backend
python -m pytest modules/infrastructure_twin/tests/test_engine.py tests/test_infrastructure_twin.py
cd ..
npm test
npm run typecheck
npm run build
```
Use the existing local setup instructions and create a test project first. Verify all four Architecture screens, import/export, version conflicts and permissions. The exact engine and engine tests passed four isolated pytest cases; full application, authenticated integration, PostgreSQL and browser tests remain release gates.

## Next vertical slices
1. Provider adapter contract, one real provider, quote provenance, inventory and lifecycle reconciliation (operator-configured credentials, idempotency, budgets, approval, outbox, leases).
2. Telemetry ingestion and measured workload calibration; trace-based cost allocation reconciled to actual provider bills.
3. Multi-resource search and measured latency distributions; scenario replay and bounded optimization.
4. Policy-controlled changes, deployment diffs and explicit approval; never equate config restore with database recovery.
5. Isolated provider-backed fault experiments with abort conditions; evidence-based investigator.
