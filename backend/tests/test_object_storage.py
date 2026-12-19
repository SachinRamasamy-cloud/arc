"""Exercise the storage control plane and atomic USD settlement with a fake provider."""
from types import SimpleNamespace
import pytest
from sqlalchemy import select
from foundation.clock import now
from foundation.errors.public import PublicError
from modules.projects.public import Project
from modules.wallets.public import Wallet, Ledger
from modules.metering.public import UsageEvent
from modules.object_storage.public import StorageBucket, StorageAccessKey
from modules.object_storage.application import service, billing

class FakeR2:
    account = "a" * 32
    endpoint = "https://" + account + ".r2.cloudflarestorage.com"

    def __init__(self):
        self.buckets = set()
        self.revoked = set()

    def ensure_bucket(self, name):
        self.buckets.add(name)
        return {"name": name}

    def issue_key(self, name, key_id, permission, expires):
        assert name in self.buckets and permission == "read_write" and expires > now()
        return "b" * 32, "one-time-secret"

    def revoke(self, token):
        self.revoked.add(token)

    def delete_bucket(self, name):
        self.buckets.remove(name)

def test_storage_lifecycle_and_usd_settlement(owner, monkeypatch):
    settings = owner["settings"]
    for name in ("object_storage_enabled", "object_storage_billing_approved", "live_enabled",
                 "pricing_approved", "legal_approved", "security_qualified"):
        setattr(settings, name, True)
    settings.legacy_billing_enabled = False
    settings.object_storage_account_id = "a" * 32
    settings.object_storage_management_token = "manager"
    settings.object_storage_token_manager = "tokens"
    settings.object_storage_analytics_token = "analytics"
    settings.object_storage_read_group = "c" * 32
    settings.object_storage_write_group = "d" * 32
    p = FakeR2()
    monkeypatch.setattr(service, "provider", lambda settings, bucket=None: p)
    with owner["db"].session() as db:
        wallet = db.scalar(select(Wallet).where(Wallet.workspace_id == owner["wid"], Wallet.environment == "live"))
        wallet.currency = "usd"
        wallet.balance_milli = 100_000
        db.commit()
        project = db.get(Project, owner["pid"])
        view = service.create_bucket(db, settings, project, "live", "test-storage", owner["user_id"])
        assert service.create_bucket(db, settings, project, "live", "test-storage", owner["user_id"])["id"] == view["id"]
        assert len(p.buckets) == 1
        bucket = db.get(StorageBucket, view["id"])
        credentials = service.issue_key(db, settings, bucket, "app", "read_write", owner["user_id"])
        assert credentials["secret_access_key"] == "one-time-secret"
        key = db.get(StorageAccessKey, credentials["key"]["id"])
        assert "secret_access_key" not in key.__table__.columns.keys()
        with pytest.raises(PublicError):
            service.delete_bucket(db, settings, bucket, bucket.name, owner["user_id"])
        db.rollback()
        service.revoke_key(db, settings, bucket, key, owner["user_id"])
        assert key.provider_token_id in p.revoked
        day = now() - now() % 86400 - 86400
        bucket.ready_at = day
        bucket.reviewed_until = day
        db.commit()
        body = SimpleNamespace(day=day, byte_seconds=str(1_000_000_000 * 86400),
                               class_a=100_000, class_b=1_000_000, evidence="provider-statement-001")
        result = billing.review_day(db, settings, bucket, body, owner["user_id"])
        assert result["amount_microusd"] == 1_001_000
        assert result["state"] == "settled"
        assert billing.review_day(db, settings, bucket, body, owner["user_id"]) == result
        db.refresh(wallet)
        assert wallet.balance_milli == 89_990
        event = db.scalar(select(UsageEvent).where(UsageEvent.service == "object_storage"))
        assert event.project_id == owner["pid"] and event.gross_milli == 10_010
        assert len(db.scalars(select(Ledger).where(Ledger.reference == event.reference)).all()) == 1
        body.evidence = "different-evidence"
        with pytest.raises(PublicError):
            billing.review_day(db, settings, bucket, body, owner["user_id"])
        db.rollback()
        assert service.delete_bucket(db, settings, bucket, bucket.name, owner["user_id"])["state"] == "deleted"
        assert not p.buckets
