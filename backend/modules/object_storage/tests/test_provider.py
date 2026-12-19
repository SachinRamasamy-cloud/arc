import hashlib
import json
from types import SimpleNamespace
import httpx
import pytest
from foundation.errors.public import PublicError
from modules.object_storage.infrastructure.providers.cloudflare_r2 import R2Provider

ACCOUNT = "a" * 32
READ = "b" * 32
WRITE = "c" * 32
TOKEN = "d" * 32
BUCKET = "arc-example"

def adapter(handler):
    return R2Provider(SimpleNamespace(object_storage_account_id=ACCOUNT,
        object_storage_management_token="management-test",
        object_storage_token_manager="token-test",
        object_storage_analytics_token="analytics-test",
        object_storage_read_group=READ, object_storage_write_group=WRITE),
        transport=httpx.MockTransport(handler))

def response(result, **extra):
    return httpx.Response(200, json={"success": True, "result": result, **extra})

def test_bucket_create_and_object_keys():
    seen = []
    def handler(req):
        seen.append((req.method, req.url.path))
        if req.method == "GET" and req.url.path.endswith("/"+BUCKET):
            return httpx.Response(404)
        if req.method == "PUT":
            return response({"name": BUCKET})
        if req.method == "GET":
            assert req.url.params["prefix"] == "folder/"
            return response([{"key": "folder/empty", "size": 0}], result_info={"is_truncated": True,"cursor":"next"})
        assert json.loads(req.content) == ["folder/../object"]
        return response([{"key": "folder/../object"}])
    p = adapter(handler)
    assert p.ensure_bucket(BUCKET)["name"] == BUCKET
    assert p.objects(BUCKET, "folder/") == {"items":[{"key":"folder/empty","size":0,"last_modified":None}],"next_cursor":"next"}
    p.delete_object(BUCKET, "folder/../object")
    assert len(seen) == 4

def test_scoped_expiring_key():
    def handler(req):
        assert req.headers["Authorization"] == "Bearer token-test"
        if req.method == "GET":
            return response([{"id": WRITE, "name": "Workers R2 Storage Bucket Item Write"}])
        payload = json.loads(req.content)
        assert payload["expires_on"] == "2023-11-14T22:13:20Z"
        assert payload["policies"] == [{"effect":"allow","resources":{
            f"com.cloudflare.edge.r2.bucket.{ACCOUNT}_default_{BUCKET}":"*"},
            "permission_groups":[{"id":WRITE}]}]
        return response({"id": TOKEN, "value": "test-value"})
    assert adapter(handler).issue_key(BUCKET,"local","read_write",1700000000) == (
        TOKEN, hashlib.sha256(b"test-value").hexdigest())

def test_wrong_permission_group_fails_closed():
    def handler(req):
        assert req.method == "GET"
        return response([{"id": WRITE, "name": "Workers R2 Storage Write"}])
    with pytest.raises(PublicError):
        adapter(handler).issue_key(BUCKET,"local","read_write",1700000000)

def test_lifecycle_preserves_provider_rules():
    default = {"id":"default","enabled":True,"conditions":{"prefix":""},
               "abortMultipartUploadsTransition":{"condition":{"type":"Age","maxAge":604800}}}
    def handler(req):
        if req.method == "GET":
            return response({"rules":[default]})
        rules=json.loads(req.content)["rules"]
        assert rules[0] == default
        assert rules[1]["deleteObjectsTransition"]["condition"]["maxAge"] == 864000
        return response({})
    assert len(adapter(handler).set_expiry(BUCKET,"temporary/",10)) == 2

def test_missing_analytics_is_not_zero():
    def handler(req):
        return httpx.Response(200,json={"data":{"viewer":{"accounts":[{"storage":[]}]}}})
    assert adapter(handler).metrics(BUCKET,1699990000,1700000000) is None
