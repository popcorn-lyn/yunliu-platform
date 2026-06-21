"""Publication approval helpers for generated notices and briefs."""

from __future__ import annotations

import re
from typing import Any


APPROVAL_SCHEMA_VERSION = "zhifutong.publication_approval.v1"


def compact_text(value: Any) -> str:
    return re.sub(r"\s+", "", str(value or ""))


def approval_check(check_id: str, label: str, status: str, severity: str, message: str) -> dict[str, str]:
    return {
        "id": check_id,
        "label": label,
        "status": status,
        "severity": severity,
        "message": message,
    }


def approval_decision(checks: list[dict[str, str]], reviewer_confirmed: bool) -> dict[str, Any]:
    if any(check["status"] == "fail" for check in checks):
        status = "blocked"
        publish_allowed = False
        next_action = "修复阻断项后重新审核。"
    elif not reviewer_confirmed:
        status = "review_required"
        publish_allowed = False
        next_action = "由负责老师人工复核后再确认发布。"
    else:
        status = "approved"
        publish_allowed = True
        next_action = "可进入正式发布或平台回复环节。"

    return {
        "schema_version": APPROVAL_SCHEMA_VERSION,
        "status": status,
        "publish_allowed": publish_allowed,
        "reviewer_confirmed": bool(reviewer_confirmed),
        "checks": checks,
        "next_action": next_action,
    }


def redaction_requires_review(redaction: dict[str, Any] | None) -> bool:
    if not isinstance(redaction, dict):
        return False
    if redaction.get("contains_sensitive_data") or redaction.get("action") in {"redacted", "blocked"}:
        return True
    return any(redaction_requires_review(value) for value in redaction.values() if isinstance(value, dict))


def build_notice_publication_approval(
    *,
    notice_text: str,
    notice_metadata: dict[str, Any],
    notice_template: dict[str, Any] | None = None,
    text_redaction: dict[str, Any] | None = None,
    metadata_redaction: dict[str, Any] | None = None,
    reviewer_confirmed: bool = False,
) -> dict[str, Any]:
    checks: list[dict[str, str]] = []
    text_compact = compact_text(notice_text)
    metadata = notice_metadata if isinstance(notice_metadata, dict) else {}

    for field, label in (
        ("topic", "通知事项"),
        ("audience", "通知对象"),
        ("deadline", "截止时间"),
    ):
        value = compact_text(metadata.get(field))
        if not value:
            checks.append(approval_check(f"{field}_present", label, "fail", "high", f"{label}不能为空。"))
        elif value not in text_compact:
            checks.append(
                approval_check(
                    f"{field}_consistency",
                    label,
                    "fail",
                    "high",
                    f"{label}未在通知正文中保持一致。",
                )
            )
        else:
            checks.append(approval_check(f"{field}_consistency", label, "pass", "info", f"{label}与正文一致。"))

    template = notice_template if isinstance(notice_template, dict) else {}
    if template.get("fallback"):
        checks.append(
            approval_check(
                "template_fallback",
                "模板回退",
                "review_required",
                "medium",
                "请求类型已回退到默认模板，发布前需要人工确认。",
            )
        )
    else:
        checks.append(approval_check("template_selected", "模板选择", "pass", "info", "通知模板已明确。"))

    if redaction_requires_review(text_redaction) or redaction_requires_review(metadata_redaction):
        checks.append(
            approval_check(
                "sensitive_content_redacted",
                "敏感信息脱敏",
                "review_required",
                "high",
                "通知正文或元数据发生脱敏，发布前必须人工确认。",
            )
        )
    else:
        checks.append(approval_check("sensitive_content", "敏感信息检查", "pass", "info", "未检测到结构化个人敏感信息。"))

    checks.append(
        approval_check(
            "human_review",
            "人工复核",
            "pass" if reviewer_confirmed else "pending",
            "high",
            "已人工确认。" if reviewer_confirmed else "正式发布前必须由负责老师确认。",
        )
    )
    return approval_decision(checks, reviewer_confirmed)


def build_brief_publication_approval(
    *,
    brief_review_summary: dict[str, Any],
    reviewer_confirmed: bool = False,
) -> dict[str, Any]:
    checked = int(brief_review_summary.get("checked") or 0)
    needs_revision = bool(brief_review_summary.get("needs_revision"))
    checks: list[dict[str, str]] = []

    if checked <= 0:
        checks.append(
            approval_check(
                "brief_review_coverage",
                "简报审核覆盖",
                "fail",
                "high",
                "缺少可追溯的简报审核检查项。",
            )
        )
    elif needs_revision:
        checks.append(
            approval_check(
                "brief_review_result",
                "简报审核结果",
                "fail",
                "high",
                "简报审核发现数字、附件或依据问题，必须修订。",
            )
        )
    else:
        checks.append(approval_check("brief_review_result", "简报审核结果", "pass", "info", "简报审核检查通过。"))

    checks.append(
        approval_check(
            "human_review",
            "人工复核",
            "pass" if reviewer_confirmed else "pending",
            "high",
            "已人工确认。" if reviewer_confirmed else "正式发布前必须由负责老师确认。",
        )
    )
    return approval_decision(checks, reviewer_confirmed)
