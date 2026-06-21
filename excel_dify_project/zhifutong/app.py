"""FastAPI application wiring."""

import os
import re
import traceback
import uuid
from contextlib import asynccontextmanager
from io import BytesIO
from pathlib import Path
from typing import Any, Optional
from urllib.parse import quote

import pandas as pd
from fastapi import Depends, FastAPI, File, Request, UploadFile
from fastapi.openapi.docs import get_redoc_html, get_swagger_ui_html
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from .briefs import (
    BRIEF_REVIEW_AGENT_NAME,
    build_brief_expected_fragments,
    build_brief_llm_prompt,
    build_brief_review_summary,
    build_employment_brief_package,
    check_brief_quality_against_fragments,
)
from .config import settings
from .consult import (
    answer_consult_question,
    clear_consult_cache,
    load_consult_knowledge,
)
from .data_quality import analyze_data_quality
from .documents import make_simple_docx
from .frontend_dist import validate_frontend_dist
from .llm import polish_text
from .employment import (
    beautify_excel,
    build_detail_export,
    build_college_degree_destination_report,
    build_final_summary_report,
    build_statistics,
    prepare_dataframe,
)
from .notice import build_notice_package
from .prompt_templates import build_notice_polish_prompt
from .publication import build_brief_publication_approval, build_notice_publication_approval
from .resource_registry import (
    load_generated_file_registry,
    prune_missing_generated_files,
    save_generated_file_registry,
)
from .security import (
    PublicError,
    can_access_file_metadata,
    can_manage_all_files,
    cleanup_expired_audit_events,
    audit_event,
    audit_file_ref,
    cleanup_expired_outputs,
    guard_llm_prompt,
    guess_content_type,
    is_public_output,
    normalize_audit_limit,
    normalize_audit_window_days,
    public_error,
    read_audit_events,
    require_audit_reader,
    require_consult_manager,
    require_employment_analysis_access,
    require_api_token,
    resolve_output_file,
    validate_consult_upload_filename,
    resolve_request_college_scope,
    resolve_request_resource_scope,
    resolve_request_role,
    sanitize_dataframe_for_excel,
    summarize_audit_events,
    safe_error_response,
    validate_excel_file_content,
    validate_upload_filename,
    validate_upload_size,
)
from .templates import HOME_PAGE


GENERATED_FILES: dict[str, dict[str, Any]] = {}

FILE_KIND_LABELS = {
    "statistics_workbook": "统计表 Excel",
    "employment_brief": "就业简报 Word",
    "generated_output": "生成文件",
}
GENERATED_FILENAME_TIMESTAMP = re.compile(r"_(\d{8})_(\d{6})(?:_[A-Za-z0-9]+)?\.[^.]+$")


@asynccontextmanager
async def lifespan(_: FastAPI):
    removed_outputs = cleanup_expired_outputs()
    removed_audit_events = cleanup_expired_audit_events()
    audit_event("outputs.cleanup", removed_count=removed_outputs)
    audit_event(
        "audit.cleanup",
        removed_count=removed_audit_events,
        retention_days=getattr(settings, "audit_retention_days", 30),
    )
    yield


app = FastAPI(
    title=settings.app_name,
    description="面向学生服务中心的就业数据分析、简报生成、通知生成与咨询问答服务",
    version=settings.app_version,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.allowed_origins),
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=[
        "Content-Type",
        "Authorization",
        "X-API-Token",
        "X-Request-ID",
        "X-Zhifutong-Role",
        "X-Zhifutong-Resource-Scope",
        "X-Zhifutong-College-Scope",
        "X-Zhifutong-Identity",
        "X-Zhifutong-Identity-Signature",
    ],
)

if settings.static_dir.is_dir():
    app.mount("/static", StaticFiles(directory=settings.static_dir), name="static")

# 新版 Vue 工作台（构建产物存在时挂载在 /app，旧版静态工作台保留在 / 作为兜底）。
if settings.frontend_dist.is_dir():
    app.mount("/app", StaticFiles(directory=settings.frontend_dist, html=True), name="spa")


@app.middleware("http")
async def add_request_id(request: Request, call_next):
    request_id = request.headers.get("x-request-id") or str(uuid.uuid4())
    request.state.request_id = request_id
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    return response


@app.get("/")
async def root():
    # 新版 Vue 工作台就绪时，根路径默认进入 /app；否则回退旧版静态工作台。
    if settings.frontend_dist.is_dir():
        return RedirectResponse(url="/app/")
    index_path = settings.static_dir / "index.html"
    if index_path.is_file():
        return FileResponse(index_path, media_type="text/html")
    return HTMLResponse(HOME_PAGE)


@app.get("/legacy")
async def legacy_workbench():
    # 旧版静态工作台兜底入口，保留以便对照与降级演示。
    index_path = settings.static_dir / "index.html"
    if index_path.is_file():
        return FileResponse(index_path, media_type="text/html")
    return HTMLResponse(HOME_PAGE)


@app.get("/sample-data/employment.xlsx")
async def sample_employment_data(request: Request):
    sample_path = settings.sample_data_dir / "employment_sample_anonymized.xlsx"
    if not sample_path.is_file():
        audit_event("sample_data.download_missing", request=request, status_code=404)
        return public_error("脱敏样例数据不存在，请检查 sample_data 目录。", status_code=404)

    audit_event("sample_data.download", request=request, status_code=200, file=audit_file_ref(sample_path.name))
    return FileResponse(
        path=sample_path,
        filename="employment_sample_anonymized.xlsx",
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@app.get("/demo/status")
async def demo_status():
    return {
        "status": "ready",
        "mode": "demo",
        "sample_data_url": "/sample-data/employment.xlsx",
        "steps": [
            {"id": "analysis", "label": "上传脱敏样例并生成统计表"},
            {"id": "brief", "label": "查看就业简报初稿和 LLM 润色提示"},
            {"id": "notice", "label": "生成催报或核查通知"},
            {"id": "qa", "label": "咨询问答返回引用来源"},
            {"id": "files", "label": "下载本次生成文件"},
        ],
        "privacy": [
            "样例数据为脱敏合成数据。",
            "默认不导出原始明细。",
            "简报、通知和咨询 Prompt 会在进入外部 LLM 前脱敏。",
        ],
    }


def build_readiness_checks() -> list[dict[str, Any]]:
    sample_path = settings.sample_data_dir / "employment_sample_anonymized.xlsx"
    frontend_findings = validate_frontend_dist(settings.frontend_dist)
    checks = [
        {
            "id": "sample_data",
            "label": "脱敏就业样例数据",
            "status": "pass" if sample_path.is_file() else "fail",
        },
        {
            "id": "static_workbench",
            "label": "静态兜底工作台",
            "status": "pass" if (settings.static_dir / "index.html").is_file() else "fail",
        },
        {
            "id": "frontend_build",
            "label": "Vue 工作台构建产物",
            "status": "pass" if not frontend_findings else "fail",
            "details": {"findings": [finding.format() for finding in frontend_findings]},
        },
        {
            "id": "output_dir",
            "label": "输出目录可写",
            "status": "pass" if settings.output_dir.is_dir() and os.access(settings.output_dir, os.W_OK) else "fail",
        },
        {
            "id": "audit_log_dir",
            "label": "审计日志目录可写",
            "status": "pass"
            if settings.audit_log_file.parent.is_dir() and os.access(settings.audit_log_file.parent, os.W_OK)
            else "fail",
        },
    ]
    return checks


@app.get("/healthz")
async def healthz():
    return {
        "status": "ok",
        "service": settings.app_name,
        "version": settings.app_version,
    }


@app.get("/readyz")
async def readyz():
    checks = build_readiness_checks()
    ready = all(item["status"] == "pass" for item in checks)
    payload = {
        "status": "ready" if ready else "not_ready",
        "service": settings.app_name,
        "version": settings.app_version,
        "checks": checks,
        "api_auth_enabled": settings.api_auth_enabled,
    }
    return payload if ready else JSONResponse(payload, status_code=503)


@app.get("/docs", include_in_schema=False)
async def swagger_docs(request: Request, _: None = Depends(require_api_token)):
    return get_swagger_ui_html(
        openapi_url=_with_query_token("/openapi.json", request),
        title=f"{settings.app_name} - API Docs",
    )


@app.get("/redoc", include_in_schema=False)
async def redoc_docs(request: Request, _: None = Depends(require_api_token)):
    return get_redoc_html(
        openapi_url=_with_query_token("/openapi.json", request),
        title=f"{settings.app_name} - ReDoc",
    )


@app.get("/openapi.json", include_in_schema=False)
async def openapi_json(_: None = Depends(require_api_token)):
    return JSONResponse(app.openapi())


def _with_query_token(url: str, request: Request) -> str:
    token = request.query_params.get("api_token")
    if not token:
        return url
    separator = "&" if "?" in url else "?"
    return f"{url}{separator}api_token={quote(token)}"


def _download_url(base_url: str, filename: str) -> str:
    return f"{base_url}/download/{quote(filename)}"


def current_request_role(request: Request) -> str:
    return getattr(request.state, "role", None) or resolve_request_role(request)


def register_generated_file(request: Request, filename: str, file_kind: str) -> None:
    role = current_request_role(request)
    resource_scope = resolve_request_resource_scope(request)
    college_scope = resolve_request_college_scope(request)
    GENERATED_FILES[filename] = {
        "file_kind": file_kind,
        "created_by_role": role,
        "resource_scope": resource_scope,
        "college_scope": college_scope,
    }
    save_generated_file_registry(settings.output_dir, GENERATED_FILES)


def infer_generated_file_kind(filename: str, metadata: Optional[dict[str, Any]]) -> str:
    file_kind = str((metadata or {}).get("file_kind") or "").strip()
    if file_kind:
        return file_kind
    suffix = Path(filename).suffix.lower()
    if suffix in {".xlsx", ".xls"}:
        return "statistics_workbook"
    if suffix == ".docx":
        return "employment_brief"
    return "generated_output"


def generated_file_kind_label(file_kind: str) -> str:
    return FILE_KIND_LABELS.get(file_kind, FILE_KIND_LABELS["generated_output"])


def generated_file_display_name(filename: str, metadata: Optional[dict[str, Any]]) -> str:
    file_kind = infer_generated_file_kind(filename, metadata)
    label = generated_file_kind_label(file_kind)
    match = GENERATED_FILENAME_TIMESTAMP.search(filename)
    if not match:
        return label
    date_text, time_text = match.groups()
    return f"{label}（{date_text[:4]}-{date_text[4:6]}-{date_text[6:]} {time_text[:2]}:{time_text[2:4]}）"


def generated_file_scope_summary(metadata: Optional[dict[str, Any]], *, allow_historical: bool) -> str:
    if not metadata:
        return "历史输出文件" if allow_historical else "本次会话文件"

    raw_college_scope = metadata.get("college_scope") or []
    if not isinstance(raw_college_scope, (list, tuple, set)):
        raw_college_scope = [raw_college_scope]
    college_scope = [
        str(item).strip()
        for item in raw_college_scope
        if str(item).strip()
    ]
    resource_scope = str(metadata.get("resource_scope") or "").strip()
    if college_scope and resource_scope:
        return f"{'、'.join(college_scope)} · {resource_scope}"
    if college_scope:
        return "、".join(college_scope)
    if resource_scope:
        return f"资源范围：{resource_scope}"
    return "本次会话文件"


def refresh_generated_file_registry() -> None:
    merged = {**GENERATED_FILES, **load_generated_file_registry(settings.output_dir)}
    pruned = prune_missing_generated_files(settings.output_dir, merged)
    if pruned != GENERATED_FILES:
        GENERATED_FILES.clear()
        GENERATED_FILES.update(pruned)
        save_generated_file_registry(settings.output_dir, GENERATED_FILES)


def visible_generated_file_names(request: Request) -> set[str]:
    refresh_generated_file_registry()
    role = current_request_role(request)
    request_scope = resolve_request_resource_scope(request)
    return {
        filename
        for filename, metadata in GENERATED_FILES.items()
        if can_access_file_metadata(role, request_scope, metadata)
    }


def can_use_historical_outputs(request: Request) -> bool:
    return bool(settings.allow_historical_outputs and can_manage_all_files(current_request_role(request)))


def file_listing_scope_label(request: Request, allow_historical: bool) -> str:
    if allow_historical:
        return "historical"
    if can_manage_all_files(current_request_role(request)):
        return "current_session"
    return "resource_scope"


def scope_dataframe_for_analysis(request: Request, df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, Any]]:
    role = current_request_role(request)
    if can_manage_all_files(role):
        return df, {
            "data_scope": "all",
            "scope_limited": False,
            "authorized_colleges": [],
            "authorized_college_count": 0,
        }

    college_scope = resolve_request_college_scope(request)
    if not college_scope:
        raise PublicError("当前角色需要提供授权学院范围。")

    prepared_df = prepare_dataframe(df)
    scoped_df = prepared_df[prepared_df["学院名称"].isin(college_scope)].copy()
    if scoped_df.empty:
        raise PublicError("授权学院范围内没有可分析数据。")

    return scoped_df, {
        "data_scope": "college_scope",
        "scope_limited": True,
        "authorized_colleges": list(college_scope),
        "authorized_college_count": len(college_scope),
    }


def write_excel_sheet(writer: pd.ExcelWriter, df: pd.DataFrame, sheet_name: str) -> None:
    sanitize_dataframe_for_excel(df).to_excel(writer, sheet_name=sheet_name, index=False)


def dataframe_records(df: pd.DataFrame) -> list[dict]:
    clean = df.astype(object).where(pd.notna(df), None)
    return clean.to_dict(orient="records")


def build_quality_report_summary(quality_result: dict) -> dict:
    report = quality_result["data_quality_report"]
    if report.empty:
        return {
            "score": quality_result["data_quality_score"],
            "total_issues": 0,
            "blocking_issues": 0,
            "warning_issues": 0,
            "top_issue_types": [],
        }

    severity_counts = report["severity"].value_counts().to_dict()
    return {
        "score": quality_result["data_quality_score"],
        "total_issues": int(len(report)),
        "blocking_issues": int(severity_counts.get("high", 0)),
        "warning_issues": int(len(report) - severity_counts.get("high", 0)),
        "top_issue_types": list(report["issue_type"].value_counts().head(5).index),
    }


def chart_data_for_api(chart_data: pd.DataFrame) -> dict:
    chart_key_map = {
        "总体落实概览": "overall",
        "学院落实率": "college_ranking",
        "学历分布": "degree_distribution",
        "未落实 Top N": "top_unimplemented",
    }
    result: dict[str, list[dict]] = {}
    for chart_name, group in chart_data.groupby("chart_name", sort=False):
        key = chart_key_map.get(str(chart_name), str(chart_name))
        result[key] = dataframe_records(group.drop(columns=["chart_name"]))
    return result


def redact_notice_package(notice_package: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Redact user-supplied notice text and metadata before returning them."""

    result = dict(notice_package)
    text_redaction = guard_llm_prompt(str(result.get("text", "")))
    result["text"] = text_redaction["text"]

    metadata = dict(result.get("metadata") or {})
    metadata_redaction_fields: dict[str, dict[str, Any]] = {}
    for field in ("topic", "audience", "deadline"):
        guarded_value = guard_llm_prompt(str(metadata.get(field, "")))
        metadata[field] = guarded_value["text"]
        metadata_redaction_fields[field] = guarded_value["redaction"]
    result["metadata"] = metadata

    contains_sensitive_data = bool(
        text_redaction["redaction"].get("contains_sensitive_data")
        or any(item.get("contains_sensitive_data") for item in metadata_redaction_fields.values())
    )
    redacted_fields = sorted(
        {
            field
            for item in [text_redaction["redaction"], *metadata_redaction_fields.values()]
            for field in item.get("redacted_fields", [])
        }
    )
    redaction_summary = {
        "contains_sensitive_data": contains_sensitive_data,
        "action": "redacted" if contains_sensitive_data else "none",
        "redacted_fields": redacted_fields,
        "text": text_redaction["redaction"],
        "metadata": metadata_redaction_fields,
    }
    return result, redaction_summary


def combine_notice_prompt_redaction(prompt_redaction: dict[str, Any], notice_redaction: dict[str, Any]) -> dict[str, Any]:
    if not notice_redaction.get("contains_sensitive_data"):
        return prompt_redaction
    redacted_fields = sorted(
        set(prompt_redaction.get("redacted_fields", []))
        | set(notice_redaction.get("redacted_fields", []))
    )
    return {
        **prompt_redaction,
        "contains_sensitive_data": True,
        "action": "redacted",
        "redacted_fields": redacted_fields,
        "types": redacted_fields,
        "source_notice_redaction": notice_redaction,
    }


@app.get("/api/status")
async def api_status():
    return {
        "status": "ok",
        "message": "智服通学生服务中心智能办公系统已启动",
        "version": settings.app_version,
        "health": "/healthz",
        "readiness": "/readyz",
        "docs": "/docs",
        "upload_api": "/excel/analyze",
        "files_api": "/files",
        "max_upload_size_mb": settings.max_upload_size_mb,
        "api_auth_enabled": settings.api_auth_enabled,
        "signed_identity_context_enabled": bool(getattr(settings, "identity_context_secret", "")),
        "historical_outputs_exposed": settings.allow_historical_outputs,
        "output_ttl_hours": settings.output_ttl_hours,
        "audit_retention_days": getattr(settings, "audit_retention_days", 30),
        "raw_detail_export_enabled": settings.export_raw_detail,
    }


@app.get("/audit/events")
async def audit_events(
    request: Request,
    event: Optional[str] = None,
    limit: int = 50,
    role: str = Depends(require_audit_reader),
):
    normalized_limit = normalize_audit_limit(limit)
    events = read_audit_events(event=event, limit=normalized_limit)
    audit_event(
        "audit.events.list",
        request=request,
        status_code=200,
        event_filter=event or "",
        limit=normalized_limit,
        returned_count=len(events),
        role=role,
    )
    return {
        "status": "success",
        "count": len(events),
        "event_filter": event or "",
        "limit": normalized_limit,
        "events": events,
    }


@app.get("/audit/summary")
async def audit_summary(
    request: Request,
    window_days: int = 7,
    role: str = Depends(require_audit_reader),
):
    normalized_window = normalize_audit_window_days(window_days)
    summary = summarize_audit_events(window_days=normalized_window)
    audit_event(
        "audit.summary.view",
        request=request,
        status_code=200,
        window_days=normalized_window,
        total_events=summary["total_events"],
        role=role,
    )
    return {
        "status": "success",
        **summary,
    }


async def get_upload_file_from_request(request: Request):
    """
    兜底读取上传文件。
    用于兼容不同前端或自动化工具上传文件字段名不固定的情况。
    """

    form = await request.form()
    received_fields = list(form.keys())

    possible_file_fields = [
        "excel_file",
        "file",
        "upload_file",
        "excel",
        "data",
        "document",
    ]

    upload_file = None
    used_field_name = None

    for field_name in possible_file_fields:
        if field_name in form:
            candidate = form[field_name]
            if hasattr(candidate, "filename") and hasattr(candidate, "read"):
                upload_file = candidate
                used_field_name = field_name
                break

    if upload_file is None:
        for field_name, candidate in form.items():
            if hasattr(candidate, "filename") and hasattr(candidate, "read"):
                upload_file = candidate
                used_field_name = field_name
                break

    if upload_file is None:
        raise PublicError(
            f"未收到上传文件。后端实际收到的字段名为：{received_fields}。"
            f"请检查请求 Body 是否为 multipart/form-data，文件字段是否正确传入。",
            error_code="UPLOAD_FILE_MISSING",
        )

    return upload_file, used_field_name, received_fields


@app.post("/excel/analyze")
@app.post("/excel/daily-dispatch")
async def analyze_excel(
    request: Request,
    excel_file: Optional[UploadFile] = File(None),
    file: Optional[UploadFile] = File(None),
    _: str = Depends(require_employment_analysis_access),
):
    audit_metadata = {}
    try:
        if excel_file is not None:
            upload_file = excel_file
            used_field_name = "excel_file"
            received_fields = ["excel_file"]
        elif file is not None:
            upload_file = file
            used_field_name = "file"
            received_fields = ["file"]
        else:
            upload_file, used_field_name, received_fields = await get_upload_file_from_request(request)

        filename = upload_file.filename or "uploaded.xlsx"
        audit_metadata = {
            "upload_file": audit_file_ref(filename),
            "used_field": used_field_name,
            "received_field_count": len(received_fields),
        }
        validate_upload_filename(filename)

        file_bytes = await upload_file.read()
        audit_metadata["size_bytes"] = len(file_bytes)
        validate_upload_size(file_bytes)
        validate_excel_file_content(filename, file_bytes)

        suffix = Path(filename).suffix.lower()
        engine = "xlrd" if suffix == ".xls" else "openpyxl"
        df = pd.read_excel(BytesIO(file_bytes), engine=engine)
        df, scope_context = scope_dataframe_for_analysis(request, df)

        stat = build_statistics(df)
        quality_result = analyze_data_quality(df)
        final_summary_report = build_final_summary_report(df)
        college_degree_destination_report = build_college_degree_destination_report(df)
        quality_report_summary = build_quality_report_summary(quality_result)

        file_id = str(uuid.uuid4())[:8]
        now_str = pd.Timestamp.now().strftime("%Y%m%d_%H%M%S")
        output_filename = f"毕业去向正式统计_{now_str}_{file_id}.xlsx"
        output_path = settings.output_dir / output_filename

        with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
            write_excel_sheet(writer, final_summary_report, "最终汇总报表")
            write_excel_sheet(writer, college_degree_destination_report, "学院学历去向统计")
            write_excel_sheet(writer, stat["overall_summary"], "总体汇总")
            write_excel_sheet(writer, stat["degree_summary"], "学历汇总")
            write_excel_sheet(writer, stat["college_summary"], "学院汇总")
            write_excel_sheet(writer, stat["unimplemented_summary"], "未落实提醒")
            write_excel_sheet(writer, quality_result["methodology"], "统计口径说明")
            write_excel_sheet(writer, quality_result["data_quality_report"], "数据质量报告")
            write_excel_sheet(writer, quality_result["abnormal_data"], "异常检测")
            write_excel_sheet(writer, quality_result["chart_data"], "图表数据")
            detail_export = build_detail_export(
                stat["detail"],
                include_raw_detail=settings.export_raw_detail,
            )
            detail_sheet_name = "原始明细_含分类" if settings.export_raw_detail else "脱敏明细_含分类"
            write_excel_sheet(writer, detail_export, detail_sheet_name)

        beautify_excel(output_path)

        brief_package = build_employment_brief_package(stat, final_summary_report)
        brief_text = brief_package["brief_text"]
        brief_expected_fragments = build_brief_expected_fragments(stat, final_summary_report)
        brief_filename = f"就业工作简报初稿_{now_str}_{file_id}.docx"
        brief_path = settings.output_dir / brief_filename
        make_simple_docx(brief_text, brief_path)
        llm_brief_prompt = build_brief_llm_prompt(
            brief_text,
            stat,
            quality_checks=brief_package["quality_checks"],
        )
        guarded_brief_prompt = guard_llm_prompt(llm_brief_prompt)

        # 简报润色已迁移到按需端点 POST /brief/polish（前端透传 llm_brief_prompt 与
        # brief_expected_fragments）。analyze 不再同步调 DeepSeek，恢复秒级响应。

        register_generated_file(request, output_filename, "statistics_workbook")
        register_generated_file(request, brief_filename, "employment_brief")
        audit_event(
            "excel.analyze.success",
            request=request,
            status_code=200,
            **audit_metadata,
            original_rows=stat["original_rows"],
            included_rows=stat["included_rows"],
            output_file=audit_file_ref(output_filename),
            brief_file=audit_file_ref(brief_filename),
            raw_detail_exported=settings.export_raw_detail,
            data_scope=scope_context["data_scope"],
            scoped_row_count=stat["included_rows"] if scope_context["scope_limited"] else 0,
            authorized_college_count=scope_context["authorized_college_count"],
            llm_prompt_redaction=guarded_brief_prompt["redaction"],
            resource_scope=resolve_request_resource_scope(request),
            college_scope=",".join(resolve_request_college_scope(request)),
        )

        base_url = str(request.base_url).rstrip("/")
        download_url = _download_url(base_url, output_filename)
        brief_download_url = _download_url(base_url, brief_filename)

        return {
            "status": "success",
            "message": "毕业去向统计与就业简报初稿生成完成",
            "received_field": used_field_name,
            "received_fields": received_fields,
            "original_filename": Path(filename).name,
            **scope_context,
            "original_rows": stat["original_rows"],
            "included_rows": stat["included_rows"],
            "college_count": stat["college_count"],
            "degree_count": stat["degree_count"],
            "total_count": stat["total_count"],
            "employed_count": stat["employed_count"],
            "further_study_count": stat["further_study_count"],
            "abroad_count": stat["abroad_count"],
            "waiting_count": stat["waiting_count"],
            "unregistered_count": stat["unregistered_count"],
            "implemented_count": stat["implemented_count"],
            "unimplemented_count": stat["unimplemented_count"],
            "implementation_rate": stat["implementation_rate"],
            "data_quality_score": quality_result["data_quality_score"],
            "warnings": quality_result["warnings"],
            "abnormal_data": dataframe_records(quality_result["abnormal_data"]),
            "quality_report_summary": quality_report_summary,
            "chart_data": chart_data_for_api(quality_result["chart_data"]),
            "methodology_sheet": "统计口径说明",
            "degree_summary": stat["degree_summary"].to_dict(orient="records"),
            "top_unimplemented": stat["unimplemented_summary"].head(10).to_dict(orient="records"),
            "download_url": download_url,
            "output_filename": output_filename,
            "brief_text": brief_text,
            "brief_template": brief_package["template_name"],
            "brief_sections": brief_package["sections"],
            "brief_quality_checks": brief_package["quality_checks"],
            "brief_review_summary": brief_package["review_summary"],
            "brief_expected_fragments": brief_expected_fragments,
            "brief_data_sources": brief_package["data_sources"],
            "brief_download_url": brief_download_url,
            "brief_filename": brief_filename,
            "llm_brief_prompt": guarded_brief_prompt["text"],
            "llm_brief_prompt_redaction": guarded_brief_prompt["redaction"],
            "raw_detail_exported": settings.export_raw_detail,
            "sheets": [
                "最终汇总报表",
                "学院学历去向统计",
                "总体汇总",
                "学历汇总",
                "学院汇总",
                "未落实提醒",
                "统计口径说明",
                "数据质量报告",
                "异常检测",
                "图表数据",
                detail_sheet_name,
            ],
        }

    except Exception as exc:
        audit_event(
            "excel.analyze.error",
            request=request,
            status_code=400,
            **audit_metadata,
            error_type=type(exc).__name__,
            error_code=getattr(exc, "error_code", ""),
            message=str(exc) if isinstance(exc, PublicError) else "服务处理失败，请检查上传内容或稍后重试。",
        )
        return safe_error_response(exc, traceback.format_exc())


@app.post("/brief/review")
async def review_brief(request: Request, _: None = Depends(require_api_token)):
    """无状态复核任意简报文本。

    仅依据请求体中的 brief_text 与 expected_fragments 复核，不读取任何统计状态，
    用于前端演示"模拟数字被误改 → 审核智能体当场抓出不一致"。
    """

    try:
        data = await request.json()
    except Exception:
        data = {}

    brief_text = data.get("brief_text")
    expected_fragments = data.get("expected_fragments", [])

    if not isinstance(brief_text, str) or not brief_text.strip():
        audit_event("brief.review.invalid", request=request, status_code=400)
        return public_error("请提供需要复核的简报文本 brief_text。", status_code=400, error_code="REQUEST_MISSING_FIELD")

    if not isinstance(expected_fragments, list):
        audit_event("brief.review.invalid", request=request, status_code=400)
        return public_error("expected_fragments 必须是期望片段列表。", status_code=400, error_code="REQUEST_MISSING_FIELD")

    normalized_fragments = [item for item in expected_fragments if isinstance(item, dict)]

    quality_checks = check_brief_quality_against_fragments(brief_text, normalized_fragments)
    review_summary = build_brief_review_summary(quality_checks)
    publication_approval = build_brief_publication_approval(
        brief_review_summary=review_summary,
        reviewer_confirmed=bool(data.get("reviewer_confirmed")),
    )
    audit_event(
        "brief.review",
        request=request,
        status_code=200,
        fragment_count=len(normalized_fragments),
        checked=review_summary["checked"],
        failed=review_summary["failed"],
        needs_revision=review_summary["needs_revision"],
        publish_allowed=publication_approval["publish_allowed"],
        publication_status=publication_approval["status"],
    )

    return {
        "status": "success",
        "review_agent": BRIEF_REVIEW_AGENT_NAME,
        "brief_quality_checks": quality_checks,
        "brief_review_summary": review_summary,
        "publication_approval": publication_approval,
    }


@app.post("/brief/polish")
async def polish_brief(request: Request, _: None = Depends(require_api_token)):
    """按需对就业简报 Prompt 调 DeepSeek 润色（从 analyze 迁出）。

    请求体透传 analyze 返回的 llm_brief_prompt 与 brief_expected_fragments：
    ``{"prompt": str, "expected_fragments": [{"target":..., "fragment":...}]}``。
    流程：guard_llm_prompt 脱敏 → polish_text → 若得到润色文本则用
    check_brief_quality_against_fragments 复核关键数字。LLM 不可用/失败/超时 →
    status=unavailable、polished=""、review=null（不报错）。
    """

    try:
        try:
            data = await request.json()
        except Exception:
            data = {}

        prompt = data.get("prompt")
        expected_fragments = data.get("expected_fragments", [])

        if not isinstance(prompt, str) or not prompt.strip():
            audit_event("brief.polish.invalid", request=request, status_code=400)
            return public_error("请提供需要润色的简报 Prompt。", status_code=400, error_code="REQUEST_MISSING_FIELD")

        if not isinstance(expected_fragments, list):
            audit_event("brief.polish.invalid", request=request, status_code=400)
            return public_error("expected_fragments 必须是期望片段列表。", status_code=400, error_code="REQUEST_MISSING_FIELD")

        normalized_fragments = [item for item in expected_fragments if isinstance(item, dict)]

        # 进 LLM 前必经脱敏。
        guarded_prompt = guard_llm_prompt(prompt)
        polished = polish_text(guarded_prompt["text"]) or ""

        if not polished:
            audit_event(
                "brief.polish.unavailable",
                request=request,
                status_code=200,
                fragment_count=len(normalized_fragments),
                llm_prompt_redaction=guarded_prompt["redaction"],
            )
            return {"status": "unavailable", "polished": "", "review": None}

        quality_checks = check_brief_quality_against_fragments(polished, normalized_fragments)
        review = {
            **build_brief_review_summary(quality_checks),
            "quality_checks": quality_checks,
        }
        publication_approval = build_brief_publication_approval(
            brief_review_summary=review,
            reviewer_confirmed=False,
        )
        audit_event(
            "brief.polish.success",
            request=request,
            status_code=200,
            fragment_count=len(normalized_fragments),
            checked=review["checked"],
            failed=review["failed"],
            needs_revision=review["needs_revision"],
            publish_allowed=publication_approval["publish_allowed"],
            publication_status=publication_approval["status"],
            llm_prompt_redaction=guarded_prompt["redaction"],
        )
        return {"status": "success", "polished": polished, "review": review, "publication_approval": publication_approval}
    except Exception as exc:
        audit_event(
            "brief.polish.error",
            request=request,
            status_code=400,
            error_type=type(exc).__name__,
            message=str(exc) if isinstance(exc, PublicError) else "简报润色失败，请稍后重试。",
        )
        return safe_error_response(exc, traceback.format_exc())


@app.post("/notice/generate")
async def generate_notice(request: Request, _: None = Depends(require_api_token)):
    try:
        data = await request.json()
    except Exception:
        data = {}

    notice_package = build_notice_package(
        topic=data.get("topic", ""),
        audience=data.get("audience", ""),
        deadline=data.get("deadline", ""),
        notice_type=data.get("notice_type", ""),
    )
    notice_package, notice_redaction = redact_notice_package(notice_package)
    notice_text = notice_package["text"]
    guarded_notice_prompt = guard_llm_prompt(build_notice_polish_prompt(notice_text, notice_package))
    llm_prompt_redaction = combine_notice_prompt_redaction(guarded_notice_prompt["redaction"], notice_redaction)
    publication_approval = build_notice_publication_approval(
        notice_text=notice_text,
        notice_metadata=notice_package["metadata"],
        notice_template=notice_package["template"],
        text_redaction=notice_redaction["text"],
        metadata_redaction=notice_redaction,
        reviewer_confirmed=False,
    )
    # 通知润色已迁移到按需端点 POST /notice/polish（前端透传 llm_prompt）。
    # notice/generate 不再同步调 DeepSeek，恢复秒级响应。
    audit_event(
        "notice.generate",
        request=request,
        status_code=200,
        notice_type=notice_package["notice_type"],
        template_id=notice_package["template"].get("id"),
        template_fallback=notice_package["template"].get("fallback"),
        publish_allowed=publication_approval["publish_allowed"],
        publication_status=publication_approval["status"],
        notice_redaction=notice_redaction,
        llm_prompt_redaction=llm_prompt_redaction,
    )

    return {
        "status": "success",
        "notice_type": notice_package["notice_type"],
        "notice_template": notice_package["template"],
        "notice_metadata": notice_package["metadata"],
        "notice_text": notice_text,
        "notice_redaction": notice_redaction,
        "publication_approval": publication_approval,
        "llm_prompt": guarded_notice_prompt["text"],
        "llm_prompt_redaction": llm_prompt_redaction,
    }


@app.post("/notice/review")
async def review_notice(request: Request, _: None = Depends(require_api_token)):
    try:
        data = await request.json()
    except Exception:
        data = {}

    notice_text = data.get("notice_text")
    if not isinstance(notice_text, str) or not notice_text.strip():
        audit_event("notice.review.invalid", request=request, status_code=400)
        return public_error("请提供需要审核的通知正文 notice_text。", status_code=400, error_code="REQUEST_MISSING_FIELD")

    notice_metadata = data.get("notice_metadata") if isinstance(data.get("notice_metadata"), dict) else {}
    notice_template = data.get("notice_template") if isinstance(data.get("notice_template"), dict) else {}
    text_redaction = guard_llm_prompt(notice_text)["redaction"]
    metadata_redaction = {
        key: guard_llm_prompt(str(value))["redaction"]
        for key, value in notice_metadata.items()
        if key in {"topic", "audience", "deadline"}
    }
    publication_approval = build_notice_publication_approval(
        notice_text=notice_text,
        notice_metadata=notice_metadata,
        notice_template=notice_template,
        text_redaction=text_redaction,
        metadata_redaction={"metadata": metadata_redaction},
        reviewer_confirmed=bool(data.get("reviewer_confirmed")),
    )
    audit_event(
        "notice.review",
        request=request,
        status_code=200,
        publish_allowed=publication_approval["publish_allowed"],
        publication_status=publication_approval["status"],
        check_count=len(publication_approval["checks"]),
    )
    return {
        "status": "success",
        "publication_approval": publication_approval,
    }


@app.post("/notice/polish")
async def polish_notice(request: Request, _: None = Depends(require_api_token)):
    """按需对通知 Prompt 调 DeepSeek 润色（从 notice/generate 迁出）。

    请求体透传 notice/generate 返回的 llm_prompt：``{"prompt": str}``。
    流程：guard_llm_prompt 脱敏 → polish_text → status=success/polished。
    LLM 不可用/失败/超时 → status=unavailable、polished=""（不报错）。
    """

    try:
        try:
            data = await request.json()
        except Exception:
            data = {}

        prompt = data.get("prompt")
        if not isinstance(prompt, str) or not prompt.strip():
            audit_event("notice.polish.invalid", request=request, status_code=400)
            return public_error("请提供需要润色的通知 Prompt。", status_code=400, error_code="REQUEST_MISSING_FIELD")

        # 进 LLM 前必经脱敏。
        guarded_prompt = guard_llm_prompt(prompt)
        polished = polish_text(guarded_prompt["text"]) or ""

        if not polished:
            audit_event(
                "notice.polish.unavailable",
                request=request,
                status_code=200,
                llm_prompt_redaction=guarded_prompt["redaction"],
            )
            return {"status": "unavailable", "polished": ""}

        audit_event(
            "notice.polish.success",
            request=request,
            status_code=200,
            llm_prompt_redaction=guarded_prompt["redaction"],
        )
        return {"status": "success", "polished": polished}
    except Exception as exc:
        audit_event(
            "notice.polish.error",
            request=request,
            status_code=400,
            error_type=type(exc).__name__,
            message=str(exc) if isinstance(exc, PublicError) else "通知润色失败，请稍后重试。",
        )
        return safe_error_response(exc, traceback.format_exc())


@app.post("/consult/ask")
async def consult_ask(request: Request, _: None = Depends(require_api_token)):
    try:
        data = await request.json()
    except Exception:
        data = {}

    question = (data.get("question") or "").strip()

    if not question:
        audit_event("consult.empty_question", request=request, status_code=400)
        return public_error("请先输入学生问题。", status_code=400, error_code="CONSULT_EMPTY_QUESTION")

    result = answer_consult_question(question)
    audit_event(
        "consult.ask",
        request=request,
        status_code=200,
        status=result.get("status"),
        retrieval_status=result.get("retrieval_status"),
        retrieval_mode=result.get("retrieval_mode"),
        handoff_required=result.get("handoff_required"),
        redaction=result.get("redaction", {}),
        source_count=len(result.get("sources", [])),
    )
    return result


@app.post("/consult/import")
async def consult_import(
    request: Request,
    file: Optional[UploadFile] = File(None),
    _: str = Depends(require_consult_manager),
):
    """手动导入咨询知识库文档（docx/pdf/txt/md），保存到咨询目录并清空知识缓存重载。"""

    audit_metadata: dict[str, Any] = {}
    try:
        upload_file = file
        if upload_file is None:
            upload_file, _used_field, _received = await get_upload_file_from_request(request)

        filename = upload_file.filename or ""
        audit_metadata = {"upload_file": audit_file_ref(filename)}
        safe_name = validate_consult_upload_filename(filename)

        file_bytes = await upload_file.read()
        audit_metadata["size_bytes"] = len(file_bytes)
        validate_upload_size(file_bytes)

        settings.consult_dir.mkdir(parents=True, exist_ok=True)
        target_path = settings.consult_dir / safe_name
        target_path.write_bytes(file_bytes)

        # 清空缓存并重载，统计本次文件实际拆分出的知识片段数量。
        clear_consult_cache()
        knowledge = load_consult_knowledge()
        chunk_count = sum(1 for item in knowledge if item.get("source") == safe_name)

        audit_event(
            "consult.import.success",
            request=request,
            status_code=200,
            **audit_metadata,
            chunk_count=chunk_count,
        )
        return {
            "status": "success",
            "filename": safe_name,
            "chunk_count": chunk_count,
        }
    except Exception as exc:
        audit_event(
            "consult.import.error",
            request=request,
            status_code=400,
            **audit_metadata,
            error_type=type(exc).__name__,
            message=str(exc) if isinstance(exc, PublicError) else "咨询知识导入失败，请检查文件格式或稍后重试。",
        )
        return safe_error_response(exc, traceback.format_exc())


@app.get("/download/{filename}")
async def download_file(
    filename: str,
    request: Request,
    _: None = Depends(require_api_token),
):
    role = current_request_role(request)
    request_scope = resolve_request_resource_scope(request)
    safe_filename = Path(filename).name
    refresh_generated_file_registry()
    file_metadata = GENERATED_FILES.get(safe_filename)
    allowed_names = visible_generated_file_names(request)
    allow_historical = can_use_historical_outputs(request)

    if not can_access_file_metadata(role, request_scope, file_metadata) and safe_filename in GENERATED_FILES:
        audit_event(
            "rbac.denied",
            request=request,
            status_code=403,
            required_roles=sorted({"admin", "employment_admin", "matching_resource_scope"}),
            role=role,
            resource="download.file",
            file=audit_file_ref(safe_filename),
            request_resource_scope=request_scope,
        )
        return public_error("当前角色无权访问该输出文件。", status_code=403, error_code="RBAC_SCOPE_DENIED")

    try:
        file_path = resolve_output_file(
            filename,
            allowed_names=allowed_names,
            allow_historical=allow_historical,
        )
    except FileNotFoundError:
        audit_event(
            "download.not_found",
            request=request,
            status_code=404,
            file=audit_file_ref(filename),
        )
        return public_error("文件不存在或已被清理。", status_code=404, error_code="OUTPUT_FILE_NOT_FOUND")
    except PublicError as exc:
        audit_event(
            "download.denied",
            request=request,
            status_code=403,
            file=audit_file_ref(filename),
            error_code=getattr(exc, "error_code", ""),
            message=str(exc),
        )
        return public_error(str(exc), status_code=exc.status_code, error_code=exc.error_code)

    audit_event(
        "download.success",
        request=request,
        status_code=200,
        file=audit_file_ref(file_path.name),
        size_bytes=file_path.stat().st_size,
    )
    return FileResponse(
        path=file_path,
        filename=file_path.name,
        media_type=guess_content_type(file_path),
    )


@app.get("/files")
async def list_files(request: Request, _: None = Depends(require_api_token)):
    base_url = str(request.base_url).rstrip("/")
    files = []
    allowed_names = visible_generated_file_names(request)
    allow_historical = can_use_historical_outputs(request)
    scope_label = file_listing_scope_label(request, allow_historical)

    for path in settings.output_dir.iterdir():
        is_current_file = allow_historical or path.name in allowed_names
        if is_current_file and is_public_output(path):
            metadata = GENERATED_FILES.get(path.name, {})
            file_kind = infer_generated_file_kind(path.name, metadata)
            files.append(
                {
                    "filename": path.name,
                    "display_name": generated_file_display_name(path.name, metadata),
                    "file_kind": file_kind,
                    "file_kind_label": generated_file_kind_label(file_kind),
                    "scope_summary": generated_file_scope_summary(metadata, allow_historical=allow_historical),
                    "size_kb": round(path.stat().st_size / 1024, 2),
                    "download_url": _download_url(base_url, path.name),
                }
            )

    files = sorted(files, key=lambda item: item["filename"], reverse=True)

    audit_event(
        "files.list",
        request=request,
        status_code=200,
        count=len(files),
        scope=scope_label,
        request_resource_scope=resolve_request_resource_scope(request),
    )
    return {
        "status": "success",
        "count": len(files),
        "scope": scope_label,
        "historical_outputs_exposed": allow_historical,
        "files": files,
    }
