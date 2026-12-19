# ARC

![ARC modular API architecture](docs/readme/architecture.svg)

**ARC** is a modular API-as-a-Service development project that brings common developer infrastructure operations—approved processing, private upload workflows, scoped access and usage management—behind a unified API and customer portal.

> **Repository status:** The current `main` branch contains this project overview, not a runnable application. The last complete development implementation reviewed here is [v0.3.3 at `29c1d1e`](https://github.com/SachinRamasamy-cloud/arc/tree/29c1d1e5aa5cd70c079b3996e8523c248c198ec3). This README does not restore the removed application code or claim a live deployment.

[Implementation snapshot](https://github.com/SachinRamasamy-cloud/arc/tree/29c1d1e5aa5cd70c079b3996e8523c248c198ec3) · [Original setup guide](https://github.com/SachinRamasamy-cloud/arc/blob/29c1d1e5aa5cd70c079b3996e8523c248c198ec3/README.md) · [Architecture](https://github.com/SachinRamasamy-cloud/arc/blob/29c1d1e5aa5cd70c079b3996e8523c248c198ec3/docs/ARCHITECTURE.md) · [Verification](https://github.com/SachinRamasamy-cloud/arc/blob/29c1d1e5aa5cd70c079b3996e8523c248c198ec3/VALIDATION_v0_3_3.md)

## Why I built ARC

Developers often rely on multiple infrastructure providers while building one application: storage in one place, compute or processing in another, plus separate authentication and usage-management integrations. That creates integration overhead, inconsistent API contracts and more infrastructure to maintain.

I designed ARC to explore a centralized developer experience. A common API, customer portal and SDKs provide access to approved processing and related infrastructure workflows while the implementation retains explicit authorization, job and financial boundaries.

The prototype does not replace general-purpose cloud hosting or every storage/compute provider. General storage, large result vaults and other service categories remain roadmap items.

## Project overview

| Area | Historical implementation |
| --- | --- |
| Public website | Next.js, React and Three.js |
| Customer portal | React, TypeScript, Vite; 24 feature modules |
| Operator console | Separate staff-only React/Vite application |
| Backend | Python, FastAPI; separate control, data and operator surfaces |
| Domain architecture | 28 domain module folders and 36 domain-owned ORM tables |
| Native core | C++20 JSON/CSV validation, conversion and approved transformations |
| Persistence | PostgreSQL, SQLAlchemy, Alembic |
| Cache and limits | Redis-backed rate/stream leases when configured |
| Storage | Private upload adapters: local development or signed Cloudflare R2 |
| Billing | Transactional credits, usage metering and Stripe adapters |
| Developer access | Scoped API keys, Python/TypeScript SDKs, replayable SSE and signed webhooks |

## Architecture

```mermaid
flowchart TD
    D["Developer / SDK"] --> E["Envoy / HTTP boundary"]
    P["Customer portal"] --> E
    O["Operator console"] --> E
    E --> C["Control API"]
    E --> A["Data API"]
    E --> S["Operator API"]
    C --> I["Identity, workspace, project and scopes"]
    A --> I
    S --> I
    I --> J["Validation, limits and idempotent admission"]
    J --> DB[("PostgreSQL: jobs, ledger and events")]
    J --> R["Redis limits when configured"]
    C --> ST["Private upload authorization"]
    P -->|"Signed upload"| OBJ[("R2 or local development storage")]
    ST --> OBJ
    DB --> W["Fenced asynchronous worker"]
    OBJ --> W
    W --> N["Resource-limited C++ executable"]
    N --> W
    W --> DB
    DB --> EV["SSE / signed webhook"]
    EV --> D
    DB --> BILL["Usage and credit settlement"]
    C --> PAY["Stripe payment adapters"]
    PAY --> DB
```

The public site, customer application and staff application have separate responsibilities. Production deployment requires isolated ASGI surfaces and dedicated workers; the combined development API is not a production configuration.

[Backend module ownership](https://github.com/SachinRamasamy-cloud/arc/blob/29c1d1e5aa5cd70c079b3996e8523c248c198ec3/docs/architecture/MODULAR_BACKEND.md) · [Frontend boundaries](https://github.com/SachinRamasamy-cloud/arc/blob/29c1d1e5aa5cd70c079b3996e8523c248c198ec3/docs/architecture/FRONTEND_BOUNDARIES.md)

## Request execution lifecycle

```mermaid
sequenceDiagram
    participant C as Customer / SDK
    participant A as Data API
    participant D as PostgreSQL
    participant W as Worker
    participant N as Native C++ engine
    C->>A: Scoped request + idempotency key
    A->>A: Authenticate and validate operation
    A->>D: Check fingerprint and reserve allowance / credits
    A-->>C: Job reference
    W->>D: Claim queued job with fenced lease
    W->>N: Execute approved operation
    N-->>W: Bounded structured output
    W->>D: Verify fence, settle or release reservation
    D-->>A: Terminal result and durable event
    A-->>C: Result / replayable SSE
```

Key invariants:

- Reusing an idempotency key with different input is a conflict.
- Admission reserves allowance and credits transactionally before execution.
- Worker claims are fenced; native processing uses an approved executable without shell expansion.
- Internal retries do not create a second billable logical operation.
- Settlement and terminal event creation occur under a durable transaction.
- SSE may replay events; clients must deduplicate event IDs.

## Processing, storage and billing

### Native processing

The C++ core handles approved JSON/CSV validation and transformations. The worker runs the native executable with bounded inputs and outputs. General arbitrary computation, unlimited binary processing and production OS sandbox qualification are not complete.

### Upload lifecycle

The customer API authorizes a private upload. The browser writes to a signed staging URL; completion verifies length and content, creates a fresh canonical object and commits its pointer. The worker hashes the verified object before processing. A staging URL cannot overwrite the verified input. Hosted R2 bypasses FastAPI for upload bytes; local storage is for development.

### Financial boundary

Stripe handles payments; PostgreSQL owns internal credits and usage. Browser redirects are not payment evidence. Signed webhook events and unique logical payment/subscription grants protect the credit ledger from duplicate issuance. Refunds or disputes freeze paid work for review; automatic audited reversal remains incomplete.

```mermaid
flowchart LR
    Q["Validated request"] --> R["Reserve allowance / credits"]
    R --> J["Execute job"]
    J -->|"Success"| S["Settle usage"]
    J -->|"Failure"| L["Release reservation"]
    S --> E["Terminal event"]
    L --> E
    P["Verified Stripe event"] --> G["Unique ledger grant"]
    G --> R
```

## Historical project structure

```text
arc/
├── apps/
│   ├── website/
│   ├── customer-portal/
│   └── operator-console/
├── packages/                 # Shared UI and typed client infrastructure
├── backend/
│   ├── entrypoints/
│   ├── modules/              # 28 business domains
│   ├── foundation/
│   └── database/
├── native/
│   ├── include/arc/
│   ├── engines/
│   │   ├── validation/
│   │   └── transformation/
│   ├── worker/
│   └── tests/
├── sdk/                      # Python and TypeScript
├── infra/
├── tests/
└── docs/
```

## Explore the implementation locally

The commands below apply to the historical snapshot, **not the current main branch**. Requirements: Python 3.13 (3.12 supported), Node.js 22+, CMake 3.20+, a C++20 compiler and Boost JSON development headers.

```bash
git clone https://github.com/SachinRamasamy-cloud/arc.git
cd arc
git checkout --detach 29c1d1e5aa5cd70c079b3996e8523c248c198ec3
```

Then follow the [original setup guide](https://github.com/SachinRamasamy-cloud/arc/blob/29c1d1e5aa5cd70c079b3996e8523c248c198ec3/README.md). It documents local environment bootstrap, native build, migrations and the development launcher. No live payment or production credentials are required for the historical development fixture.

| Development surface | Local URL |
| --- | --- |
| Public website | http://localhost:3000 |
| Customer portal | http://localhost:5173 |
| Operator console | http://localhost:5174 |
| Combined development API | http://localhost:8000 |

## Recorded validation

| Check | Historical result |
| --- | --- |
| Independent Python backend cases | 162 passed across two disjoint groups |
| Native C++ CTest | 2 passed |
| Shared TypeScript logic and SDK | 13 passed |
| Billing/upload frontend logic | 9 passed |
| Workflow graph tests | 11 passed |
| Navigation/search logic | 3 passed |
| TypeScript/TSX syntax and local imports | 65 files, 0 errors |
| Release guard | Not ready (correctly blocked) |

The full backend command timed out and was split into independent groups. Third-party-dependent frontend builds, browser tests, real PostgreSQL/Redis, hosted R2, live Stripe and production load/security qualification were not executed in the recorded environment. These are historical results, not newly run tests.

[Detailed verification](https://github.com/SachinRamasamy-cloud/arc/blob/29c1d1e5aa5cd70c079b3996e8523c248c198ec3/VALIDATION_v0_3_3.md) · [Feature status](https://github.com/SachinRamasamy-cloud/arc/blob/29c1d1e5aa5cd70c079b3996e8523c248c198ec3/docs/FEATURE_STATUS.md) · [Release gates](https://github.com/SachinRamasamy-cloud/arc/blob/29c1d1e5aa5cd70c079b3996e8523c248c198ec3/docs/RELEASE.md)

## Scope and roadmap

| Implemented in development snapshot | Not qualified or planned |
| --- | --- |
| JSON/CSV processing, approved workflows | General compute hosting and unrestricted processing |
| Scoped access, uploads and job events | Live provider end-to-end qualification |
| Credit ledger and Stripe adapters | Automated reversals and commercial pricing rollout |
| Modular applications and SDKs | Browser, security, load and operational qualification |

ARC is an engineering case study, not a currently available commercial API service.

## Author

**Sachin Ramasamy** — Full-Stack Software Engineer

[Portfolio](https://sachinrtech.vercel.app/) · [GitHub](https://github.com/SachinRamasamy-cloud/arc)
