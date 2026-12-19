# ARC independent Object Storage

This is a separate R2 control plane, not Processing Files. In the customer portal choose Infrastructure → Object Storage in a Live project. Create a bucket, open Connect & keys, generate a read-only or read/write key and copy its one-time secret to your server's secret store. The physical bucket name, endpoint and region auto are shown in the UI. Use AWS CLI, boto3, AWS SDK or rclone directly against R2. ARC never proxies file contents, validates media types or imposes processing's 16 MB / retention restrictions. Provider object sizes, multipart, object-count, naming, account and API limits apply. Completed objects persist unless deleted or explicitly expired. No automatic deletion on low balance. The provider can clean incomplete multipart uploads.

## Configuration (secret store, not Git)

Set ARC_OBJECT_STORAGE_ACCOUNT_ID, ARC_OBJECT_STORAGE_MANAGEMENT_TOKEN, ARC_OBJECT_STORAGE_TOKEN_MANAGER, ARC_OBJECT_STORAGE_ANALYTICS_TOKEN, ARC_OBJECT_STORAGE_READ_GROUP, ARC_OBJECT_STORAGE_WRITE_GROUP. The management token needs R2 bucket/object management for a dedicated ARC provider account. Token management needs account-token creation/list/revocation and permission-group access; use least privilege. Analytics needs access to R2 GraphQL datasets. Verify the bucket-item permission groups are the exact read and write groups. Never reuse a customer token for administration. Account IDs and permission groups are 32-character hex identifiers. See .env.example for flags, wallet admission threshold and key TTL.

Apply Alembic migration 0007_object_storage via the normal backend migration workflow. Run the scheduler/worker continuously; it polls provider estimates, checks key expiry and wallet eligibility, revokes stale or blocked keys, and retries pending reviewed settlements. No object payload passes through ARC. CORS and optional expiry are management API features; edits preserve rules not owned by ARC. Do not mutate bucket policy out-of-band concurrently. Provider credentials expire; rotate before expiry. For browser clients use signed URLs created by a trusted backend; never ship an S3 secret to the browser.

## Financial safety

Preview rates are $0.03/decimal GB per 30 days, $5/million Class A and $0.50/million Class B; not approved retail prices. Rate version is fixed at bucket creation. Provider telemetry is estimated/possibly sampled, not authoritative billing data. The operator Object Storage page accepts independently reconciled byte-seconds and billable request counts, plus a reconciliation evidence reference, for each completed UTC day in sequence. Exact rational arithmetic rounds once per bucket/day to $0.0001. Reviewed charges settle atomically against the USD wallet and create usage events and ledger entries; replay is idempotent, changed evidence conflicts. Low funds leave a pending charge and block new access; existing keys are revoked by the worker. Overdue daily review also blocks access. Direct R2 requests cannot guarantee zero overdraft; outages, revocation propagation, in-flight uploads and retained bytes can incur provider cost.

## Release gates

Disabled by default. Do not set ARC_OBJECT_STORAGE_ENABLED / ARC_OBJECT_STORAGE_BILLING_APPROVED until real provider API compatibility, cross-bucket denial, expiry/revocation, multipart transfers (including larger than 16 MB), zero-byte objects, privacy/deletion, CORS, lifecycle, provider limits and billing reconciliation are verified. Confirm Cloudflare commercial/contract terms and actual billable byte-second/request evidence availability. Only Standard pricing is modeled: verify Standard-only enforcement with direct keys or add storage-class-specific/retrieval/minimum-duration pricing before launch. Reconcile account-level charges/free tiers and provider pricing changes. Establish a process for correcting reviewed statements and disputes. Automatic ingestion of authoritative billing statements is not implemented; sampled analytics never automatically charge a customer. Operator review is currently required. No production credentials or provider resources are supplied by this implementation.

## References

- https://developers.cloudflare.com/r2/api/s3/api/
- https://developers.cloudflare.com/r2/api/tokens/
- https://developers.cloudflare.com/r2/platform/limits/
- https://developers.cloudflare.com/r2/observability/metrics-analytics/
- https://developers.cloudflare.com/r2/pricing/
