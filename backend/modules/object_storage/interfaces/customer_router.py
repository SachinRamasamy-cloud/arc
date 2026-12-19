"""Project-scoped object storage management endpoints. No upload bodies."""
from fastapi import APIRouter, Request, Depends, Query
from sqlalchemy import select
from foundation.database.dependencies import db_session
from foundation.errors.public import PublicError
from modules.authorization.public import current_user, project_access
from modules.object_storage.public import StorageBucket, StorageAccessKey, StorageUsageSample, StorageChargeDay
from modules.object_storage.application import service
from modules.object_storage.application.billing import charge_view
from modules.object_storage.interfaces.schemas import BucketCreate, KeyCreate, ConfirmDelete, ObjectDelete, BrowserOrigins, ExpiryRule
from modules.audit.application.use_cases import audit

router = APIRouter(prefix="/api/console/v1/projects/{pid}/object-storage", tags=["object-storage"])

def scope(pid, environment, request, db, permission="files", write=False, finance=False):
    if environment not in ("test", "live"):
        raise PublicError("INVALID_INPUT")
    user, session = current_user(request, db)
    project, _, _ = project_access(db, pid, user, permission)
    if write:
        if environment != "live":
            raise PublicError("LIVE_UNAVAILABLE")
        if not user.totp_secret or not session.mfa:
            raise PublicError("MFA_REQUIRED")
        if finance:
            project_access(db, pid, user, "finance")
        request.app.state.limiter.check([("object-storage:" + project.workspace_id, 30)])
    return user, project

@router.get("/buckets")
def buckets(pid: str, request: Request, environment: str = "live", limit: int = Query(50, ge=1, le=100),
            offset: int = Query(0, ge=0), db=Depends(db_session)):
    user, project = scope(pid, environment, request, db, "read")
    _, _, member = project_access(db, pid, user, "read")
    settings = request.app.state.settings
    rows = db.scalars(select(StorageBucket).where(StorageBucket.project_id == pid,
             StorageBucket.workspace_id == project.workspace_id, StorageBucket.environment == environment,
             StorageBucket.state != "deleted").order_by(StorageBucket.created_at.desc(), StorageBucket.id)
             .offset(offset).limit(limit + 1)).all()
    items = [service.bucket_view(db, b) for b in rows[:limit]]
    if member.role not in ("owner", "admin", "billing"):
        for item in items:
            item.pop("settled_microusd", None)
            item.pop("unsettled_microusd", None)
    return {"items": items,
            "next_offset": offset + limit if len(rows) > limit else None,
            "enabled": environment == "live" and service.enabled(settings),
            "minimum_wallet_microusd": settings.object_storage_min_available_microusd,
            "key_ttl_seconds": settings.object_storage_key_ttl_seconds,
            "rates": {"storage_gb_month_microusd": settings.object_storage_storage_rate_microusd,
                      "class_a_million_microusd": settings.object_storage_class_a_rate_microusd,
                      "class_b_million_microusd": settings.object_storage_class_b_rate_microusd}}

@router.post("/buckets", status_code=201)
def create(pid: str, body: BucketCreate, request: Request, environment: str = "live", db=Depends(db_session)):
    user, project = scope(pid, environment, request, db, "build", True, True)
    return service.create_bucket(db, request.app.state.settings, project, environment, body.name, user.id)

@router.post("/buckets/{bid}/delete")
def delete(pid: str, bid: str, body: ConfirmDelete, request: Request, environment: str = "live", db=Depends(db_session)):
    user, project = scope(pid, environment, request, db, "build", True, True)
    bucket = service.scope_bucket(db, project, environment, bid)
    return service.delete_bucket(db, request.app.state.settings, bucket, body.name, user.id)

@router.get("/buckets/{bid}/keys")
def keys(pid: str, bid: str, request: Request, environment: str = "live", db=Depends(db_session)):
    _, project = scope(pid, environment, request, db, "keys")
    bucket = service.scope_bucket(db, project, environment, bid)
    return {"items": [service.key_view(k) for k in db.scalars(select(StorageAccessKey)
                .where(StorageAccessKey.bucket_id == bucket.id, StorageAccessKey.state != "revoked")
                .order_by(StorageAccessKey.created_at.desc()))]}

@router.post("/buckets/{bid}/keys", status_code=201)
def issue(pid: str, bid: str, body: KeyCreate, request: Request, environment: str = "live", db=Depends(db_session)):
    user, project = scope(pid, environment, request, db, "keys", True, True)
    bucket = service.scope_bucket(db, project, environment, bid)
    return service.issue_key(db, request.app.state.settings, bucket, body.label, body.permission, user.id)

@router.post("/buckets/{bid}/keys/{kid}/revoke")
def revoke(pid: str, bid: str, kid: str, request: Request, environment: str = "live", db=Depends(db_session)):
    user, project = scope(pid, environment, request, db, "keys", True, True)
    bucket = service.scope_bucket(db, project, environment, bid)
    key = db.get(StorageAccessKey, kid)
    if not key or key.bucket_id != bucket.id:
        raise PublicError("NOT_FOUND")
    return service.revoke_key(db, request.app.state.settings, bucket, key, user.id)

@router.get("/buckets/{bid}/objects")
def objects(pid: str, bid: str, request: Request, environment: str = "live",
            prefix: str = Query("", max_length=1024), cursor: str | None = Query(None, max_length=4096), db=Depends(db_session)):
    _, project = scope(pid, environment, request, db)
    bucket = service.scope_bucket(db, project, environment, bid)
    if bucket.state != "active":
        raise PublicError("CONFLICT")
    request.app.state.limiter.check([("object-storage-list:" + project.workspace_id, 60)])
    return service.provider(request.app.state.settings, bucket).objects(bucket.provider_name, prefix, cursor)

@router.post("/buckets/{bid}/objects/delete")
def delete_object(pid: str, bid: str, body: ObjectDelete, request: Request, environment: str = "live", db=Depends(db_session)):
    user, project = scope(pid, environment, request, db, "files", True)
    bucket = service.scope_bucket(db, project, environment, bid)
    if bucket.state != "active":
        raise PublicError("CONFLICT")
    # Deletion remains available on low balance. No automatic data deletion.
    service.provider(request.app.state.settings, bucket).delete_object(bucket.provider_name, body.key)
    audit(db, user.id, "object_storage.object_deleted", bucket.id, bucket.workspace_id)
    db.commit()
    return {"deleted": True}

@router.get("/buckets/{bid}/usage")
def usage(pid: str, bid: str, request: Request, environment: str = "live", db=Depends(db_session)):
    _, project = scope(pid, environment, request, db, "finance")
    bucket = service.scope_bucket(db, project, environment, bid)
    samples = db.scalars(select(StorageUsageSample).where(StorageUsageSample.bucket_id == bid)
                        .order_by(StorageUsageSample.observed_at.desc()).limit(96)).all()
    charges = db.scalars(select(StorageChargeDay).where(StorageChargeDay.bucket_id == bid)
                        .order_by(StorageChargeDay.day.desc()).limit(62)).all()
    return {"bucket": service.bucket_view(db, bucket),
            "samples": [{"observed_at": s.observed_at, "stored_bytes": str(s.stored_bytes),
                         "object_count": str(s.object_count)} for s in reversed(samples)],
            "charges": [charge_view(r) for r in charges], "basis": "reviewed_daily_usage"}

@router.get("/buckets/{bid}/settings")
def bucket_settings(pid: str, bid: str, request: Request, environment: str = "live", db=Depends(db_session)):
    _, project = scope(pid, environment, request, db, "files")
    bucket = service.scope_bucket(db, project, environment, bid)
    if bucket.state != "active":
        raise PublicError("CONFLICT")
    request.app.state.limiter.check([("object-storage-settings:" + project.workspace_id, 30)])
    p = service.provider(request.app.state.settings, bucket)
    return {"cors": p.rules(bucket.provider_name, "cors"), "lifecycle": p.rules(bucket.provider_name, "lifecycle")}

def config_bucket(pid, bid, environment, request, db):
    from modules.metering.application.accounting import lock_workspace
    user, project = scope(pid, environment, request, db, "build", True, True)
    bucket = service.scope_bucket(db, project, environment, bid)
    lock_workspace(db, project.workspace_id)
    db.refresh(bucket)
    if bucket.state != "active":
        raise PublicError("CONFLICT")
    return user, bucket, service.provider(request.app.state.settings, bucket)

@router.put("/buckets/{bid}/cors")
def cors(pid: str, bid: str, body: BrowserOrigins, request: Request, environment: str = "live", db=Depends(db_session)):
    user, bucket, p = config_bucket(pid, bid, environment, request, db)
    rules = p.set_browser_origins(bucket.provider_name, body.origins)
    audit(db, user.id, "object_storage.cors_updated", bucket.id, bucket.workspace_id)
    db.commit()
    return {"rules": rules}

@router.put("/buckets/{bid}/expiry")
def expiry(pid: str, bid: str, body: ExpiryRule, request: Request, environment: str = "live", db=Depends(db_session)):
    user, bucket, p = config_bucket(pid, bid, environment, request, db)
    rules = p.set_expiry(bucket.provider_name, body.prefix, body.days)
    audit(db, user.id, "object_storage.expiry_updated", bucket.id, bucket.workspace_id)
    db.commit()
    return {"rules": rules}
