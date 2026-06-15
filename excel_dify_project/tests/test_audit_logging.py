import json
from pathlib import Path

from fastapi.testclient import TestClient

import zhifutong.app as app_module
from zhifutong import security
from zhifutong.app import app
from zhifutong.security import audit_event, audit_file_ref


class AuditSettings:
    def __init__(self, root: Path):
        self.output_dir = root / "outputs"
        self.output_dir.mkdir()
        self.audit_log_enabled = True
        self.audit_log_file = root / "logs" / "audit.log"
        self.allow_historical_outputs = False
        self.api_token = ""

    @property
    def api_auth_enabled(self):
        return bool(self.api_token)


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_audit_event_redacts_sensitive_metadata_and_hashes_file_names(tmp_path, monkeypatch):
    settings = AuditSettings(tmp_path)
    monkeypatch.setattr(security, "settings", settings)

    audit_event(
        "unit.test",
        question="学生张三，学号202612345678，手机号13800138000",
        file=audit_file_ref("张三-202612345678-就业数据.xlsx"),
    )

    records = read_jsonl(settings.audit_log_file)
    serialized = json.dumps(records, ensure_ascii=False)

    assert records[0]["event"] == "unit.test"
    assert "13800138000" not in serialized
    assert "202612345678" not in serialized
    assert "张三-202612345678-就业数据.xlsx" not in serialized
    assert records[0]["metadata"]["file"]["suffix"] == ".xlsx"
    assert records[0]["metadata"]["file"]["name_hash"]


def test_file_list_writes_safe_audit_record(tmp_path, monkeypatch):
    settings = AuditSettings(tmp_path)
    monkeypatch.setattr(security, "settings", settings)
    monkeypatch.setattr(app_module, "settings", settings)

    client = TestClient(app)
    response = client.get("/files", headers={"X-Request-ID": "audit-test-001"})

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "audit-test-001"
    records = read_jsonl(settings.audit_log_file)

    assert records[-1]["event"] == "files.list"
    assert records[-1]["actor"] == "local_demo"
    assert records[-1]["request_id"] == "audit-test-001"
    assert records[-1]["path"] == "/files"
    assert records[-1]["metadata"]["count"] == 0


def test_auth_failure_writes_audit_record_without_token(tmp_path, monkeypatch):
    settings = AuditSettings(tmp_path)
    settings.api_token = "expected-token"
    monkeypatch.setattr(security, "settings", settings)
    monkeypatch.setattr(app_module, "settings", settings)

    client = TestClient(app)
    response = client.get(
        "/files",
        headers={
            "Authorization": "Bearer wrong-token-13800138000",
            "X-Request-ID": "auth-denied-001",
        },
    )

    assert response.status_code == 401
    records = read_jsonl(settings.audit_log_file)
    serialized = json.dumps(records, ensure_ascii=False)

    assert records[-1]["event"] == "auth.failed"
    assert records[-1]["actor"] == "token_invalid_or_missing"
    assert records[-1]["request_id"] == "auth-denied-001"
    assert "wrong-token" not in serialized
    assert "13800138000" not in serialized


def test_authenticated_request_writes_authenticated_actor(tmp_path, monkeypatch):
    settings = AuditSettings(tmp_path)
    settings.api_token = "expected-token"
    monkeypatch.setattr(security, "settings", settings)
    monkeypatch.setattr(app_module, "settings", settings)

    client = TestClient(app)
    response = client.get(
        "/files",
        headers={
            "Authorization": "Bearer expected-token",
            "X-Request-ID": "auth-ok-001",
        },
    )

    assert response.status_code == 200
    records = read_jsonl(settings.audit_log_file)

    assert records[-1]["event"] == "files.list"
    assert records[-1]["actor"] == "authenticated"
    assert records[-1]["request_id"] == "auth-ok-001"
