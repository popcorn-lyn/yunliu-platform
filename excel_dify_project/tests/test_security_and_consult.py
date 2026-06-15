import os
from datetime import datetime, timedelta
from pathlib import Path

from fastapi.testclient import TestClient
import pandas as pd
import pytest

import zhifutong.app as app_module
from zhifutong import security
from zhifutong.app import app
from zhifutong.employment import build_detail_export
from zhifutong.security import (
    PublicError,
    cleanup_expired_outputs,
    redact_dataframe,
    resolve_output_file,
    sanitize_dataframe_for_excel,
)


class DummySettings:
    def __init__(self, output_dir: Path):
        self.output_dir = output_dir
        self.api_token = ""
        self.output_ttl_hours = 24
        self.allow_historical_outputs = False

    @property
    def api_auth_enabled(self):
        return bool(self.api_token)


def test_resolve_output_file_rejects_historical_download_by_default(tmp_path, monkeypatch):
    historical_file = tmp_path / "毕业去向正式统计_20260101_000000_history.xlsx"
    historical_file.write_bytes(b"not a real workbook")
    monkeypatch.setattr(security, "settings", DummySettings(tmp_path))

    with pytest.raises(PublicError, match="本次服务会话"):
        resolve_output_file(historical_file.name, allowed_names=set(), allow_historical=False)


def test_resolve_output_file_rejects_illegal_suffix(tmp_path, monkeypatch):
    unsafe_file = tmp_path / "毕业去向正式统计_20260101_000000_history.pdf"
    unsafe_file.write_bytes(b"not public")
    monkeypatch.setattr(security, "settings", DummySettings(tmp_path))

    with pytest.raises(PublicError, match="文件类型"):
        resolve_output_file(unsafe_file.name, allowed_names={unsafe_file.name}, allow_historical=False)


def test_consult_empty_question_returns_public_400():
    client = TestClient(app)

    response = client.post("/consult/ask", json={"question": "   "})

    assert response.status_code == 400
    assert response.json() == {"status": "error", "message": "请先输入学生问题。"}


def test_sensitive_files_require_token_when_configured(tmp_path, monkeypatch):
    settings = DummySettings(tmp_path)
    settings.api_token = "secret-token"
    monkeypatch.setattr(security, "settings", settings)
    monkeypatch.setattr(app_module, "settings", settings)

    client = TestClient(app)

    unauthorized = client.get("/files")
    authorized = client.get("/files", headers={"Authorization": "Bearer secret-token"})

    assert unauthorized.status_code == 401
    assert authorized.status_code == 200
    assert authorized.json()["scope"] == "current_session"


def test_cleanup_expired_outputs_only_removes_old_public_outputs(tmp_path, monkeypatch):
    settings = DummySettings(tmp_path)
    settings.output_ttl_hours = 24
    monkeypatch.setattr(security, "settings", settings)

    now = datetime(2026, 6, 15, 12, 0, 0)
    old_file = tmp_path / "毕业去向正式统计_20260614_010000_old.xlsx"
    fresh_file = tmp_path / "毕业去向正式统计_20260615_110000_new.xlsx"
    private_file = tmp_path / "server.log"
    keep_file = tmp_path / ".gitkeep"

    for path in [old_file, fresh_file, private_file, keep_file]:
        path.write_text("demo", encoding="utf-8")

    old_time = (now - timedelta(hours=25)).timestamp()
    fresh_time = (now - timedelta(hours=1)).timestamp()
    os.utime(old_file, (old_time, old_time))
    os.utime(fresh_file, (fresh_time, fresh_time))
    os.utime(private_file, (old_time, old_time))
    os.utime(keep_file, (old_time, old_time))

    assert cleanup_expired_outputs(now=now) == 1
    assert not old_file.exists()
    assert fresh_file.exists()
    assert private_file.exists()
    assert keep_file.exists()


def test_redact_dataframe_masks_sensitive_fields_and_patterns():
    df = pd.DataFrame(
        [
            {
                "姓名": "测试学生",
                "手机号": "13800138000",
                "邮箱": "student@example.edu",
                "备注": "身份证 210102200001011234",
                "学院名称": "合成学院",
            }
        ]
    )

    redacted = redact_dataframe(df)

    assert redacted.loc[0, "手机号"] == "138****8000"
    assert redacted.loc[0, "邮箱"] == "st***@example.edu"
    assert redacted.loc[0, "备注"] == "身份证 2101**********1234"


def test_detail_export_defaults_to_minimal_redacted_columns():
    detail = pd.DataFrame(
        [
            {
                "姓名": "测试学生",
                "学号": "202600000001",
                "学院名称": "合成学院",
                "学历": "本科",
                "毕业去向简称": "签就业协议形式就业",
                "去向分类": "就业",
                "是否落实": "是",
            }
        ]
    )

    exported = build_detail_export(detail)

    assert list(exported.columns) == ["学院名称", "学历", "毕业去向简称", "去向分类", "是否落实"]
    assert "姓名" not in exported.columns
    assert "学号" not in exported.columns


def test_sanitize_dataframe_for_excel_escapes_formula_like_strings():
    df = pd.DataFrame(
        [
            {
                "学院名称": "=HYPERLINK(\"http://example.com\")",
                "毕业去向简称": "+SUM(1,1)",
                "学历": "-1+2",
                "备注": "@cmd",
                "人数": 3,
            }
        ]
    )

    sanitized = sanitize_dataframe_for_excel(df)

    assert sanitized.loc[0, "学院名称"].startswith("'=")
    assert sanitized.loc[0, "毕业去向简称"].startswith("'+")
    assert sanitized.loc[0, "学历"].startswith("'-")
    assert sanitized.loc[0, "备注"].startswith("'@")
    assert sanitized.loc[0, "人数"] == 3
