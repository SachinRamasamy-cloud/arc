"""Control plane for persistent private provider buckets. No data-plane proxy."""
from uuid import uuid4
from sqlalchemy import select, update, func
from foundation.clock import now
from foundation.errors.public import PublicError
from modules.projects.public import Project
from modules.tenancy.public import Workspace
from modules.wallets.public import Wallet
from modules.metering.application.accounting import lock_workspace
from modules.object_storage.public import StorageBucket, StorageAccessKey, StorageUsageSample, StorageChargeDay
from modules.object_storage.infrastructure.providers.cloudflare_r2 import R2Provider
from modules.audit.application.use_cases import audit

def enabled(settings):
    return bool(settings.object_storage_enabled and settings.object_storage_billing_approved
                and settings.live_enabled and settings.pricing_approved
                and settings.legal_approved and settings.security_qualified
                and not settings.legacy_billing_enabled
                and settings.object_storage_account_id and settings.object_storage_management_token
                and settings.object_storage_token_manager and settings.object_storage_analytics_token
                and settings.object_storage_read_group and settings.object_storage_write_group)

def provider(settings, bucket=None):
    p = R2Provider(settings)
    if bucket and bucket.provider_account != p.account:
        raise PublicError("INTEGRATION_UNAVAILABLE")
    return p

def blocked(db, settings, workspace_id):
    wallet = db.scalar(select(Wallet).where(Wallet.workspace_id == workspace_id,
                        Wallet.environment == "live").execution_options(populate_existing=True))
    ws = db.get(Workspace, workspace_id, populate_existing=True)
    if not enabled(settings) or not ws or ws.status != "active":
        return "LIVE_UNAVAILABLE"
    if not wallet or wallet.currency != "usd":
        return "WALLET_MIGRATION_REQUIRED"
    if wallet.frozen:
        return "FORBIDDEN"
    if (wallet.balance_milli - wallet.held_milli) * 100 < settings.object_storage_min_available_microusd:
        return "INSUFFICIENT_FUNDS"
    if db.scalar(select(StorageChargeDay.bucket_id).join(StorageBucket, StorageBucket.id == StorageChargeDay.bucket_id)
                 .where(StorageBucket.workspace_id == workspace_id, StorageChargeDay.settled_at.is_(None),
                        StorageChargeDay.charge_quanta > 0).limit(1)):
        return "INSUFFICIENT_FUNDS"
    # Stop renewing credentials when daily evidence is overdue. This is a safety
    # gate, not an assertion that external usage can never exceed wallet funds.
    cutoff = now() - now() % 86400 - 86400
    if db.scalar(select(StorageBucket.id).where(StorageBucket.workspace_id == workspace_id,
        StorageBucket.ready_at.is_not(None), StorageBucket.reviewed_until < cutoff,
        (StorageBucket.deleted_at.is_(None) | (StorageBucket.reviewed_until <= StorageBucket.deleted_at))).limit(1)):
        return "STORAGE_REVIEW_REQUIRED"
    return None

def guard(db, settings, workspace_id):
    reason = blocked(db, settings, workspace_id)
    if reason:
        raise PublicError(reason)

def scope_bucket(db, project, environment, bid):
    row = db.scalar(select(StorageBucket).where(StorageBucket.id == bid,
                    StorageBucket.project_id == project.id, StorageBucket.workspace_id == project.workspace_id,
                    StorageBucket.environment == environment))
    if not row:
        raise PublicError("NOT_FOUND")
    return row

def key_view(key):
    return {"id": key.id, "label": key.label, "permission": key.permission,
            "state": key.state, "created_at": key.created_at, "expires_at": key.expires_at}

def bucket_view(db, row):
    sample = db.scalar(select(StorageUsageSample).where(StorageUsageSample.bucket_id == row.id)
                       .order_by(StorageUsageSample.observed_at.desc()).limit(1))
    charges = db.execute(select(func.coalesce(func.sum(StorageChargeDay.charge_quanta), 0),
                  func.coalesce(func.sum(StorageChargeDay.charge_quanta).filter(StorageChargeDay.settled_at.is_not(None)), 0))
                  .where(StorageChargeDay.bucket_id == row.id)).one()
    metrics = None if sample is None else {
        "observed_at": sample.observed_at, "collected_at": sample.collected_at,
        "stored_bytes": str(sample.stored_bytes), "object_count": str(sample.object_count),
        "pending_uploads": str(sample.pending_uploads), "window_start": sample.window_start,
        "window_end": sample.window_end, "operations": sample.operations,
        "bytes_uploaded": str(sample.bytes_uploaded), "bytes_downloaded": str(sample.bytes_downloaded),
        "basis": "provider_analytics_estimate"}
    return {"id": row.id, "name": row.name, "bucket": row.provider_name, "state": row.state,
            "environment": row.environment, "created_at": row.created_at, "ready_at": row.ready_at,
            "deleted_at": row.deleted_at, "reviewed_until": row.reviewed_until, "storage_class": "Standard", "region": "auto",
            "endpoint": "https://" + row.provider_account + ".r2.cloudflarestorage.com",
            "price_version": row.price_version, "rates": {
                "storage_gb_month_microusd": row.storage_rate, "class_a_million_microusd": row.class_a_rate,
                "class_b_million_microusd": row.class_b_rate},
            "metrics": metrics, "settled_microusd": int(charges[1]) * 100,
            "unsettled_microusd": int(charges[0] - charges[1]) * 100}

def create_bucket(db, settings, project, environment, name, actor_id):
    if environment != "live":
        raise PublicError("LIVE_UNAVAILABLE")
    p = provider(settings)
    wid = project.workspace_id
    lock_workspace(db, wid)
    guard(db, settings, wid)
    locked = db.execute(update(Project).where(Project.id == project.id, Project.workspace_id == wid,
                        Project.archived.is_(False)).values(name=Project.name))
    if locked.rowcount != 1:
        raise PublicError("CONFLICT")
    row = db.scalar(select(StorageBucket).where(StorageBucket.project_id == project.id,
                    StorageBucket.environment == environment, StorageBucket.active_name == name))
    if row:
        if row.state == "active":
            return bucket_view(db, row)
        if row.state != "provisioning" or row.updated_at > now() - 60 or row.provider_account != p.account:
            raise PublicError("CONFLICT")
        row.updated_at = now()
    else:
        bid = uuid4().hex
        row = StorageBucket(id=bid, workspace_id=wid, project_id=project.id, environment=environment,
                    name=name, active_name=name, provider_account=p.account, provider_name="arc-" + bid,
                    state="provisioning", price_version=settings.object_storage_price_version,
                    storage_rate=settings.object_storage_storage_rate_microusd,
                    class_a_rate=settings.object_storage_class_a_rate_microusd,
                    class_b_rate=settings.object_storage_class_b_rate_microusd)
        db.add(row)
        audit(db, actor_id, "object_storage.provision_requested", bid, wid)
    db.commit()  # Persist ownership before external side effects.
    p.ensure_bucket(row.provider_name)
    lock_workspace(db, wid)
    db.refresh(row)
    if row.state != "provisioning":
        raise PublicError("CONFLICT")
    row.state = "active"
    row.ready_at = row.updated_at = now()
    row.reviewed_until = row.ready_at - row.ready_at % 86400
    audit(db, actor_id, "object_storage.provisioned", row.id, wid)
    db.commit()
    return bucket_view(db, row)

def issue_key(db, settings, bucket, label, permission, actor_id):
    p = provider(settings, bucket)
    wid = bucket.workspace_id
    lock_workspace(db, wid)
    guard(db, settings, wid)
    db.refresh(bucket)
    if bucket.state != "active" or permission not in ("read", "read_write"):
        raise PublicError("CONFLICT")
    # All paid direct access is time-limited; no file-size or capacity restriction.
    expires = now() + settings.object_storage_key_ttl_seconds
    key = StorageAccessKey(id=uuid4().hex, bucket_id=bucket.id, label=label,
             permission=permission, expires_at=expires, state="issuing")
    db.add(key)
    audit(db, actor_id, "object_storage.key_requested", key.id, wid)
    db.commit()
    # Never retry a token creation whose outcome is unknown. The worker reconciles
    # the durable issuing intent by exact token name. No secret is stored in ARC.
    token_id, secret = p.issue_key(bucket.provider_name, key.id, permission, expires)
    lock_workspace(db, wid)
    db.refresh(bucket)
    db.refresh(key)
    key.provider_token_id = token_id
    key.updated_at = now()
    reason = blocked(db, settings, wid)
    if key.state != "issuing" or bucket.state != "active" or reason:
        key.state = "revoking"
        db.commit()
        revoke_key(db, settings, bucket, key, actor_id)
        raise PublicError(reason or "CONFLICT")
    key.state = "active"
    audit(db, actor_id, "object_storage.key_issued", key.id, wid)
    db.commit()
    return {"key": key_view(key), "access_key_id": token_id, "secret_access_key": secret,
            "endpoint": p.endpoint, "bucket": bucket.provider_name, "region": "auto"}

def revoke_key(db, settings, bucket, key, actor_id="system"):
    p = provider(settings, bucket)
    wid = bucket.workspace_id
    lock_workspace(db, wid)
    db.refresh(key)
    if key.bucket_id != bucket.id:
        raise PublicError("NOT_FOUND")
    if key.state == "revoked":
        return key_view(key)
    if key.state == "issuing" and key.updated_at > now() - 60:
        raise PublicError("CONFLICT")
    key.state = "revoking"
    key.updated_at = now()
    db.commit()
    if key.provider_token_id:
        p.revoke(key.provider_token_id)
    else:
        p.reconcile_key(key.id)
    lock_workspace(db, wid)
    db.refresh(key)
    key.state = "revoked"
    key.updated_at = now()
    audit(db, actor_id, "object_storage.key_revoked", key.id, wid)
    db.commit()
    return key_view(key)

def delete_bucket(db, settings, bucket, confirmation, actor_id):
    if confirmation != bucket.name:
        raise PublicError("INVALID_INPUT")
    p = provider(settings, bucket)
    wid = bucket.workspace_id
    lock_workspace(db, wid)
    db.refresh(bucket)
    if bucket.state == "deleted":
        return bucket_view(db, bucket)
    if bucket.state not in ("active", "deleting"):
        raise PublicError("CONFLICT")
    if bucket.state == "deleting" and bucket.updated_at > now() - 60:
        raise PublicError("CONFLICT")
    if db.scalar(select(StorageAccessKey.id).where(StorageAccessKey.bucket_id == bucket.id,
                        StorageAccessKey.state != "revoked").limit(1)):
        raise PublicError("CONFLICT", fields=[{"field": "bucket", "message": "Revoke all access keys before deleting the empty bucket."}])
    bucket.state = "deleting"
    bucket.updated_at = now()
    db.commit()
    try:
        # Provider refuses to delete a non-empty bucket or pending multipart uploads.
        p.delete_bucket(bucket.provider_name)
    except PublicError as exc:
        if exc.code == "CONFLICT":
            lock_workspace(db, wid)
            db.refresh(bucket)
            bucket.state = "active"
            bucket.updated_at = now()
            db.commit()
        raise
    lock_workspace(db, wid)
    db.refresh(bucket)
    bucket.state = "deleted"
    bucket.active_name = None
    bucket.deleted_at = bucket.updated_at = now()
    audit(db, actor_id, "object_storage.bucket_deleted", bucket.id, wid)
    db.commit()
    return bucket_view(db, bucket)

def collect_metrics(db, settings, bucket):
    end = now()
    start = end - 86400
    # Stamp attempts first to avoid a failing bucket starving the rest of the sweep.
    bucket.checked_at = end
    db.commit()
    p = provider(settings, bucket)
    sample = p.metrics(bucket.provider_name, start, end)
    if sample is None:
        return
    lock_workspace(db, bucket.workspace_id)
    db.refresh(bucket)
    if bucket.state != "active":
        return
    old = db.get(StorageUsageSample, (bucket.id, sample["observed_at"]))
    values = dict(sample, collected_at=end, window_start=start, window_end=end)
    if old:
        for k, v in values.items():
            setattr(old, k, v)
    else:
        db.add(StorageUsageSample(bucket_id=bucket.id, **values))
    db.commit()
