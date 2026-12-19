"""R2 control-plane API only. Customer object bytes use native S3 directly."""
import hashlib
import re
from datetime import datetime, timezone
import httpx
from foundation.errors.public import PublicError

API = "https://api.cloudflare.com/client/v4"
HEX = re.compile(r"[0-9a-f]{32}")
BUCKET = re.compile(r"[a-z0-9][a-z0-9-]{1,61}[a-z0-9]")

def utc_iso(ts):
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

def s3_secret(value):
    if not isinstance(value, str) or not value:
        raise ValueError("missing provider token")
    return hashlib.sha256(value.encode()).hexdigest()

class R2Provider:
    def __init__(self, settings, transport=None):
        self.account = settings.object_storage_account_id
        self.manager = settings.object_storage_management_token
        self.token_manager = settings.object_storage_token_manager
        self.analytics_token = settings.object_storage_analytics_token
        self.groups = {"read": settings.object_storage_read_group,
                       "read_write": settings.object_storage_write_group}
        self.transport = transport
        if not HEX.fullmatch(self.account) or not self.manager or not self.token_manager:
            raise PublicError("INTEGRATION_UNAVAILABLE")

    @property
    def endpoint(self):
        return "https://" + self.account + ".r2.cloudflarestorage.com"

    def _request(self, method, path, *, token=None, payload=None, params=None, missing=False):
        try:
            with httpx.Client(timeout=httpx.Timeout(10, connect=4), follow_redirects=False,
                              trust_env=False, transport=self.transport) as client:
                response = client.request(method, API + path, headers={"Authorization": "Bearer " + (token or self.manager)},
                                          json=payload, params=params)
            if missing and response.status_code == 404:
                return None
            if response.status_code in (400, 409) and method == "DELETE":
                raise PublicError("CONFLICT")
            if not response.is_success:
                raise PublicError("SERVICE_UNAVAILABLE")
            body = response.json()
            if not isinstance(body, dict) or body.get("success") is not True:
                raise PublicError("SERVICE_UNAVAILABLE")
            return body
        except (httpx.HTTPError, ValueError, TypeError):
            raise PublicError("SERVICE_UNAVAILABLE") from None

    def _bucket(self, name):
        if not BUCKET.fullmatch(name):
            raise PublicError("INVALID_INPUT")
        return "/accounts/" + self.account + "/r2/buckets/" + name

    def ensure_bucket(self, name):
        path = self._bucket(name)
        data = self._request("GET", path, missing=True)
        if data is None:
            data = self._request("PUT", path)
        result = data.get("result") or {}
        if result.get("name") != name or result.get("jurisdiction", "default") != "default" or result.get("storage_class", "Standard") != "Standard":
            raise PublicError("SERVICE_UNAVAILABLE")
        return result

    def delete_bucket(self, name):
        self._request("DELETE", self._bucket(name), missing=True)

    def objects(self, name, prefix="", cursor=None):
        params = {"per_page": 100, "prefix": prefix}
        if cursor:
            params["cursor"] = cursor
        data = self._request("GET", self._bucket(name) + "/objects", params=params)
        rows = data.get("result")
        info = data.get("result_info") or {}
        if not isinstance(rows, list):
            raise PublicError("SERVICE_UNAVAILABLE")
        items = [{"key": row["key"], "size": int(row["size"]), "last_modified": row.get("last_modified")}
                 for row in rows]
        next_cursor = info.get("cursor") if info.get("is_truncated") else None
        if info.get("is_truncated") and not next_cursor:
            raise PublicError("SERVICE_UNAVAILABLE")
        return {"items": items, "next_cursor": next_cursor}

    def delete_object(self, name, key):
        # Bulk endpoint avoids path normalization of legitimate arbitrary S3 keys.
        if not isinstance(key, str) or not key or len(key.encode("utf-8")) > 1024:
            raise PublicError("INVALID_INPUT")
        data = self._request("DELETE", self._bucket(name) + "/objects", payload=[key])
        if not any(row.get("key") == key for row in (data.get("result") or [])):
            raise PublicError("SERVICE_UNAVAILABLE")

    def issue_key(self, name, key_id, permission, expires_at):
        self._bucket(name)
        group = self.groups.get(permission, "")
        if not HEX.fullmatch(group):
            raise PublicError("INTEGRATION_UNAVAILABLE")
        # Verify configured IDs correspond to the bucket-item permission, never an admin group.
        endpoint = "/accounts/" + self.account + "/tokens"
        groups = self._request("GET", endpoint + "/permission_groups", token=self.token_manager)
        expected = "Workers R2 Storage Bucket Item " + ("Read" if permission == "read" else "Write")
        if not any(row.get("id") == group and row.get("name") == expected and
                   row.get("is_selectable", True) for row in groups.get("result", [])):
            raise PublicError("INTEGRATION_UNAVAILABLE")
        resource = f"com.cloudflare.edge.r2.bucket.{self.account}_default_{name}"
        data = self._request("POST", endpoint, token=self.token_manager, payload={
            "name": "arc-storage-" + key_id,
            "expires_on": utc_iso(expires_at),
            "policies": [{"effect": "allow", "resources": {resource: "*"},
                          "permission_groups": [{"id": group}]}]})
        row = data.get("result") or {}
        token_id, value = row.get("id", ""), row.get("value")
        if not isinstance(token_id, str) or not HEX.fullmatch(token_id) or not value:
            raise PublicError("SERVICE_UNAVAILABLE")
        return token_id, s3_secret(value)

    def revoke(self, token_id):
        if not HEX.fullmatch(token_id):
            raise PublicError("INVALID_INPUT")
        self._request("DELETE", "/accounts/" + self.account + "/tokens/" + token_id,
                      token=self.token_manager, missing=True)

    def reconcile_key(self, key_id):
        # Unknown outcome after token POST: never repeat issuance. Find exact named
        # token and revoke it; lost secrets cannot be recovered. Expiry bounds risk.
        path = "/accounts/" + self.account + "/tokens"
        for page in range(1, 101):
            body = self._request("GET", path, token=self.token_manager,
                                 params={"page": page, "per_page": 50})
            rows = body.get("result")
            if not isinstance(rows, list):
                raise PublicError("SERVICE_UNAVAILABLE")
            for row in rows:
                if row.get("name") == "arc-storage-" + key_id:
                    self.revoke(row["id"])
            info = body.get("result_info") or {}
            if len(rows) < 50 or (info.get("total_pages") is not None and page >= info["total_pages"]):
                return
        raise PublicError("SERVICE_UNAVAILABLE")

    def rules(self, name, kind):
        if kind not in ("cors", "lifecycle"):
            raise PublicError("INVALID_INPUT")
        data = self._request("GET", self._bucket(name) + "/" + kind, missing=(kind == "cors"))
        if data is None:
            return []
        result = data.get("result")
        if not isinstance(result, dict) or not isinstance(result.get("rules"), list):
            raise PublicError("SERVICE_UNAVAILABLE")
        return result["rules"]

    def set_browser_origins(self, name, origins):
        path = self._bucket(name) + "/cors"
        rules = [r for r in self.rules(name, "cors") if r.get("id") != "arc-browser"]
        if origins:
            rules.append({"id": "arc-browser", "allowed": {"origins": origins,
                          "methods": ["GET", "HEAD", "PUT", "POST", "DELETE"], "headers": ["*"]},
                          "exposeHeaders": ["ETag"], "maxAgeSeconds": 3600})
        if rules:
            self._request("PUT", path, payload={"rules": rules})
        else:
            self._request("DELETE", path, missing=True)
        return rules

    def set_expiry(self, name, prefix, days):
        # Preserve the provider's multipart-abort and any independently managed rules.
        rules = [r for r in self.rules(name, "lifecycle") if r.get("id") != "arc-expiry"]
        if days is not None:
            rules.append({"id": "arc-expiry", "enabled": True, "conditions": {"prefix": prefix},
                          "deleteObjectsTransition": {"condition": {"type": "Age", "maxAge": days * 86400}}})
        self._request("PUT", self._bucket(name) + "/lifecycle", payload={"rules": rules})
        return rules

    def metrics(self, name, start, end):
        self._bucket(name)
        if not self.analytics_token:
            raise PublicError("INTEGRATION_UNAVAILABLE")
        query = """query ArcBucket($accountTag: string!, $bucketName: string!, $startDate: Time!, $endDate: Time!) {
          viewer { accounts(filter: {accountTag: $accountTag}) {
            storage: r2StorageAdaptiveGroups(limit: 1, orderBy: [datetime_DESC],
              filter: {bucketName: $bucketName, datetime_geq: $startDate, datetime_lt: $endDate}) {
              max { payloadSize metadataSize objectCount uploadCount } dimensions { datetime }
            }
            operations: r2OperationsAdaptiveGroups(limit: 1000,
              filter: {bucketName: $bucketName, datetime_geq: $startDate, datetime_lt: $endDate}) {
              sum { requests } dimensions { actionType }
            }
            bandwidth: r2BandwidthUsageAdaptiveGroups(limit: 1,
              filter: {bucketName: $bucketName, datetime_geq: $startDate, datetime_lt: $endDate}) {
              sum { bytesUpload bytesDownload }
            }
          } }
        }"""
        try:
            with httpx.Client(timeout=httpx.Timeout(10, connect=4), follow_redirects=False,
                              trust_env=False, transport=self.transport) as client:
                r = client.post(API + "/graphql", headers={"Authorization": "Bearer " + self.analytics_token},
                    json={"query": query, "variables": {"accountTag": self.account, "bucketName": name,
                            "startDate": utc_iso(start), "endDate": utc_iso(end)}})
            r.raise_for_status()
            body = r.json()
            if body.get("errors"):
                raise ValueError("analytics unavailable")
            row = body["data"]["viewer"]["accounts"][0]
            if not row["storage"]:
                return None  # No observation is not a measured zero.
            s = row["storage"][0]
            t = int(datetime.fromisoformat(s["dimensions"]["datetime"].replace("Z", "+00:00")).timestamp())
            if not start <= t < end or len(row["operations"]) >= 1000:
                raise ValueError("invalid or incomplete analytics window")
            totals = row["bandwidth"][0]["sum"] if row["bandwidth"] else {}
            result = {"observed_at": t, "stored_bytes": int(s["max"]["payloadSize"]),
                    "object_count": int(s["max"]["objectCount"]), "pending_uploads": int(s["max"]["uploadCount"]),
                    "operations": {x["dimensions"]["actionType"]: int(x["sum"]["requests"]) for x in row["operations"]},
                    "bytes_uploaded": int(totals.get("bytesUpload") or 0),
                    "bytes_downloaded": int(totals.get("bytesDownload") or 0)}
            if any(v < 0 or v > 2**63-1 for k,v in result.items() if k != "operations") or any(v < 0 for v in result["operations"].values()):
                raise ValueError("invalid analytics")
            return result
        except (httpx.HTTPError, ValueError, TypeError, KeyError, IndexError, AttributeError, OverflowError):
            raise PublicError("SERVICE_UNAVAILABLE") from None
