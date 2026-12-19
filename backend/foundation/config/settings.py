"""Configuration. Production is fail-closed until deployment evidence is supplied."""
from pathlib import Path
from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_MODULE_PATH = Path(__file__).resolve()
_SOURCE_ROOT = _MODULE_PATH.parents[3]
# Editable installs use the checkout's .env; installed wheels use the working directory.
ROOT = _SOURCE_ROOT if _MODULE_PATH == _SOURCE_ROOT / 'backend/foundation/config/settings.py' else Path.cwd()

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix='ARC_', env_file=str(ROOT / '.env'), extra='ignore')
    env: str = 'development'
    database_url: str = 'sqlite:///./.local/arc.sqlite'
    secret_key: str = ''
    encryption_key: str = ''
    api_origin: str = 'http://127.0.0.1:8000'
    portal_origin: str = 'http://127.0.0.1:5173'
    operator_origin: str = 'http://127.0.0.1:5174'
    site_origin: str = 'http://127.0.0.1:3000'
    storage_mode: str = 'local'
    storage_dir: str = '.local/objects'
    mail_mode: str = 'local'
    native_path: str = 'native/build/arc-engine'
    redis_url: str = ''
    r2_endpoint: str = ''
    r2_bucket: str = ''
    r2_access_key: str = ''
    r2_secret_key: str = ''
    # Independent storage account; never expose these management credentials to clients.
    object_storage_enabled: bool = False
    object_storage_billing_approved: bool = False
    object_storage_account_id: str = ''
    object_storage_management_token: str = ''
    object_storage_token_manager: str = ''
    object_storage_analytics_token: str = ''
    object_storage_read_group: str = ''
    object_storage_write_group: str = ''
    object_storage_key_ttl_seconds: int = 86400
    object_storage_min_available_microusd: int = 1_000_000
    object_storage_price_version: str = 'development-storage-1'
    object_storage_storage_rate_microusd: int = 30_000
    object_storage_class_a_rate_microusd: int = 5_000_000
    object_storage_class_b_rate_microusd: int = 500_000
    stripe_secret_key: str = ''
    stripe_webhook_secret: str = ''
    stripe_credit_price_id: str = ''
    stripe_plan_price_id: str = ''
    # Legacy purchase paths are retained only for an explicitly controlled transition.
    legacy_billing_enabled: bool = False
    wallet_topup_min_minor: int = 100
    wallet_topup_max_minor: int = 100_000
    stripe_credit_pack_milli: int = 100_000
    stripe_credit_pack_minor: int = 1000
    stripe_plan_minor: int = 2900
    stripe_plan_allowance_milli: int = 300_000
    currency: str = 'usd'
    # Every billed operation snapshots these settings. Replace dev prices before live use.
    price_version: str = 'development-2'
    processing_base_milli: int = 500
    processing_kib_milli: int = 100
    records_per_1000_milli: int = 1000
    storage_gb_month_milli: int = 1000
    storage_quota_bytes: int = 256_000_000
    records_quota_bytes: int = 16_000_000
    records_quota_count: int = 10_000
    record_max_bytes: int = 65_536
    receipt_quota_bytes: int = 64_000_000
    receipt_quota_count: int = 4096
    live_enabled: bool = False
    legal_approved: bool = False
    pricing_approved: bool = False
    security_qualified: bool = False
    backup_qualified: bool = False
    smtp_host: str = ''
    smtp_port: int = 587
    smtp_user: str = ''
    smtp_password: str = ''
    mail_from: str = ''
    max_body_bytes: int = 2_000_000
    max_file_bytes: int = 16_000_000
    session_seconds: int = 28_800
    worker_timeout_seconds: int = 20
    job_lease_seconds: int = 90
    allow_local_webhooks: bool = False

    @model_validator(mode='after')
    def validate_security(self):
        if len(self.secret_key) < 32:
            raise ValueError('ARC_SECRET_KEY must be randomly generated (at least 32 characters). Run scripts/bootstrap.py.')
        from cryptography.fernet import Fernet
        try:
            Fernet(self.encryption_key.encode())
        except Exception as exc:
            raise ValueError('ARC_ENCRYPTION_KEY must be a generated Fernet key.') from exc
        if min(self.processing_base_milli, self.processing_kib_milli, self.records_per_1000_milli, self.storage_gb_month_milli) < 0:
            raise ValueError('Billing rates must be nonnegative')
        if self.currency not in ('usd','eur','gbp','inr'):
            raise ValueError('This release supports USD, EUR, GBP and INR minor units only')
        if not self.legacy_billing_enabled and self.currency != 'usd':
            raise ValueError('Monetary wallets currently require USD')
        if not 100 <= self.wallet_topup_min_minor <= self.wallet_topup_max_minor <= 10_000_000:
            raise ValueError('Invalid wallet top-up bounds')
        if self.env == 'production' and self.live_enabled and not self.legacy_billing_enabled and not self.stripe_secret_key.startswith('sk_live_'):
            raise ValueError('Production monetary wallets require live Stripe credentials')
        if not self.price_version or len(self.price_version) > 64:
            raise ValueError('A bounded price version is required')
        if self.env not in {'development', 'test', 'production'}:
            raise ValueError('Unknown environment')
        import re
        if not 900 <= self.object_storage_key_ttl_seconds <= 604800:
            raise ValueError('Object storage keys require a bounded expiry (15 minutes to 7 days)')
        rates=(self.object_storage_storage_rate_microusd,self.object_storage_class_a_rate_microusd,self.object_storage_class_b_rate_microusd)
        if any(not 0 <= rate <= 1_000_000_000 for rate in rates) or not 100 <= self.object_storage_min_available_microusd <= 1_000_000_000:
            raise ValueError('Invalid object storage rates or wallet safety threshold')
        if not self.object_storage_price_version or len(self.object_storage_price_version)>64:
            raise ValueError('An object storage price version is required')
        if self.object_storage_enabled:
            if not (self.object_storage_billing_approved and self.live_enabled and self.pricing_approved and not self.legacy_billing_enabled and self.legal_approved and self.security_qualified):
                raise ValueError('Object storage requires approved billing, live access, legal and security qualification')
            if self.object_storage_price_version.startswith('development'):
                raise ValueError('Publish approved object storage pricing before enabling it')
            if not all(re.fullmatch(r'[0-9a-f]{32}',v) for v in (self.object_storage_account_id,self.object_storage_read_group,self.object_storage_write_group)):
                raise ValueError('Configure the Cloudflare account and bucket-item permission group IDs')
            if not all((self.object_storage_management_token,self.object_storage_token_manager,self.object_storage_analytics_token)):
                raise ValueError('Configure independent R2 management, token and analytics credentials')
        if self.env == 'production':
            missing = []
            if not self.database_url.startswith('postgresql'): missing.append('PostgreSQL')
            if not self.redis_url: missing.append('Redis')
            if self.storage_mode != 'r2': missing.append('private R2')
            if self.mail_mode != 'smtp' or not self.smtp_host or not self.mail_from: missing.append('transactional mail')
            for name in ('api_origin', 'portal_origin', 'operator_origin', 'site_origin'):
                if not getattr(self, name).startswith('https://'): missing.append(name + ' HTTPS')
            if self.allow_local_webhooks: missing.append('disable local webhooks')
            if not self.security_qualified: missing.append('security qualification')
            if not self.backup_qualified: missing.append('restore qualification')
            if not self.legal_approved: missing.append('approved legal documents')
            if self.live_enabled and self.price_version.startswith('development'):
                missing.append('published price version')
            if self.live_enabled and not (self.pricing_approved and self.stripe_secret_key and self.stripe_webhook_secret):
                missing.append('approved pricing and verified Stripe configuration')
            if missing: raise ValueError('Production blocked: ' + ', '.join(missing))
        if self.storage_mode == 'r2' and not all((self.r2_endpoint, self.r2_bucket, self.r2_access_key, self.r2_secret_key)):
            raise ValueError('R2 storage requires all private bucket credentials')
        return self

    @property
    def secure_cookies(self): return self.env == 'production'

    def cookie(self, audience: str, kind: str = 'session') -> str:
        return ('__Host-' if self.secure_cookies else '') + f'arc_{audience}_{kind}'
