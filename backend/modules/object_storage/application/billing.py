"""Reviewed usage settlement. Dashboard analytics never mint financial debits."""
from sqlalchemy import select
from foundation.clock import now
from foundation.errors.public import PublicError
from modules.object_storage.public import StorageBucket, StorageChargeDay
from modules.object_storage.domain.pricing import charge_quanta
from modules.wallets.public import Ledger
from modules.metering.public import UsageEvent
from modules.metering.application.accounting import lock_workspace, debit_funds, record_usage
from modules.audit.application.use_cases import audit

def charge_view(row):
    return {"bucket_id": row.bucket_id, "day": row.day, "byte_seconds": row.byte_seconds,
            "class_a": row.class_a, "class_b": row.class_b,
            "amount_microusd": row.charge_quanta * 100, "settled_at": row.settled_at,
            "state": "settled" if row.settled_at is not None else "payment_required"}

def settle_day(db, bucket, row):
    lock_workspace(db, bucket.workspace_id)
    db.refresh(row)
    if row.settled_at is not None:
        return charge_view(row)
    row.attempted_at = now()
    ref = f"object-storage:{bucket.id}:{row.day}"
    # Ledger and event effects are atomic with the reviewed statement.
    if db.scalar(select(Ledger.id).where(Ledger.reference == ref)) or db.scalar(select(UsageEvent.id).where(UsageEvent.reference == ref)):
        raise PublicError("CONFLICT")
    try:
        included, paid = debit_funds(db, bucket.workspace_id, bucket.environment,
                                   row.charge_quanta, monetary=True)
    except PublicError as exc:
        if exc.code in ("INSUFFICIENT_FUNDS", "FORBIDDEN", "WALLET_MIGRATION_REQUIRED"):
            return charge_view(row)
        raise
    db.add(Ledger(workspace_id=bucket.workspace_id, environment=bucket.environment,
                  reference=ref, kind="usage", amount_milli=-paid,
                  description="Object storage daily settlement"))
    record_usage(db, workspace_id=bucket.workspace_id, project_id=bucket.project_id,
        environment=bucket.environment, reference=ref, service="object_storage",
        operation="daily_settlement", quantity=1, unit="bucket_day",
        price_version=bucket.price_version, gross=row.charge_quanta, included=included, prepaid=paid)
    row.settled_at = now()
    return charge_view(row)

def review_day(db, settings, bucket, body, actor):
    if not settings.object_storage_billing_approved or bucket.environment != "live":
        raise PublicError("INTEGRATION_UNAVAILABLE")
    lock_workspace(db, bucket.workspace_id)
    db.refresh(bucket)
    if (bucket.ready_at is None or body.day < bucket.ready_at - bucket.ready_at % 86400
        or body.day + 86400 > now() or
        (bucket.deleted_at is not None and body.day > bucket.deleted_at - bucket.deleted_at % 86400)):
        raise PublicError("INVALID_INPUT")
    try:
        charge = charge_quanta(int(body.byte_seconds), body.class_a, body.class_b,
                               bucket.storage_rate, bucket.class_a_rate, bucket.class_b_rate)
    except ValueError:
        raise PublicError("INVALID_INPUT") from None
    row = db.get(StorageChargeDay, (bucket.id, body.day))
    fingerprint = (body.byte_seconds, body.class_a, body.class_b, body.evidence, charge)
    if row:
        if fingerprint != (row.byte_seconds, row.class_a, row.class_b, row.evidence, row.charge_quanta):
            raise PublicError("CONFLICT")
    else:
        if body.day != bucket.reviewed_until:
            raise PublicError("CONFLICT",fields=[{"field":"day","message":"Review every bucket UTC day in chronological order, including zero-usage days."}])
        bucket.reviewed_until = body.day + 86400
        row = StorageChargeDay(bucket_id=bucket.id, day=body.day, byte_seconds=body.byte_seconds,
                  class_a=body.class_a, class_b=body.class_b, charge_quanta=charge,
                  evidence=body.evidence, reviewed_by=actor)
        db.add(row)
        db.flush()
        audit(db, actor, "object_storage.day_reviewed", bucket.id, bucket.workspace_id,
              reason=str(body.day))
    result = settle_day(db, bucket, row)
    db.commit()
    return result
