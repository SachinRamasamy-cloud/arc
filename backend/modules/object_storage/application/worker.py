"""Bounded provider telemetry, key revocation and reviewed-charge retries."""
import logging
from sqlalchemy import select
from foundation.clock import now
from foundation.errors.public import PublicError
from modules.object_storage.public import StorageBucket, StorageAccessKey, StorageChargeDay
from modules.object_storage.application.service import blocked, collect_metrics, revoke_key
from modules.object_storage.application.billing import settle_day

log = logging.getLogger("arc.object_storage")

def run_batch(database, settings, limit=20):
    if not settings.object_storage_account_id:
        return
    # Include disabled deployments: disabling provisioning must not disable revocation.
    with database.session() as db:
        ids = list(db.execute(select(StorageAccessKey.id, StorageBucket.id)
                   .join(StorageBucket, StorageBucket.id == StorageAccessKey.bucket_id)
                   .where(StorageAccessKey.state != "revoked")
                   .order_by(StorageAccessKey.updated_at).limit(limit)).all())
    for kid, bid in ids:
        try:
            with database.session() as db:
                key, bucket = db.get(StorageAccessKey, kid), db.get(StorageBucket, bid)
                if not key or not bucket or key.state == "revoked":
                    continue
                should_revoke = (key.expires_at <= now() or key.state in ("revoking", "issuing")
                                 or bucket.state != "active" or blocked(db, settings, bucket.workspace_id))
                if key.state == "issuing" and key.updated_at > now() - 60:
                    continue
                if should_revoke:
                    revoke_key(db, settings, bucket, key)
                else:
                    # Round-robin checks for healthy credentials.
                    key.updated_at = now()
                    db.commit()
        except PublicError as exc:
            log.warning("credential_reconcile_failed key=%s code=%s", kid, exc.code)
    with database.session() as db:
        ids = list(db.scalars(select(StorageBucket.id).where(StorageBucket.state == "active",
                   StorageBucket.checked_at < now() - 900).order_by(StorageBucket.checked_at).limit(limit)))
    for bid in ids:
        try:
            with database.session() as db:
                bucket = db.get(StorageBucket, bid)
                if bucket and bucket.state == "active":
                    collect_metrics(db, settings, bucket)
        except PublicError as exc:
            log.warning("storage_metrics_unavailable bucket=%s code=%s", bid, exc.code)
    if not settings.object_storage_billing_approved:
        return
    with database.session() as db:
        rows = list(db.execute(select(StorageChargeDay.bucket_id, StorageChargeDay.day)
                    .where(StorageChargeDay.settled_at.is_(None)).order_by(StorageChargeDay.attempted_at, StorageChargeDay.day).limit(limit)).all())
    for bid, day in rows:
        try:
            with database.session() as db:
                bucket, row = db.get(StorageBucket, bid), db.get(StorageChargeDay, (bid, day))
                if bucket and row:
                    settle_day(db, bucket, row)
                    db.commit()
        except PublicError as exc:
            log.warning("storage_settlement_failed bucket=%s code=%s", bid, exc.code)
