from fastapi import FastAPI, UploadFile, File, Form, Request
from fastapi.responses import FileResponse
import pandas as pd
import os
import uuid
import json

app = FastAPI()

OUTPUT_DIR = "outputs"
os.makedirs(OUTPUT_DIR, exist_ok=True)


def apply_filters(df: pd.DataFrame, filters: list) -> pd.DataFrame:
    """
    根据筛选规则过滤数据。
    支持：
    =、!=、contains、>、<、>=、<=
    """
    for rule in filters:
        field = rule.get("field")
        op = rule.get("op")
        value = rule.get("value")

        if not field or field not in df.columns:
            continue

        if op == "=":
            df = df[df[field].astype(str) == str(value)]

        elif op == "!=":
            df = df[df[field].astype(str) != str(value)]

        elif op == "contains":
            df = df[df[field].astype(str).str.contains(str(value), na=False)]

        elif op == ">":
            df = df[pd.to_numeric(df[field], errors="coerce") > float(value)]

        elif op == "<":
            df = df[pd.to_numeric(df[field], errors="coerce") < float(value)]

        elif op == ">=":
            df = df[pd.to_numeric(df[field], errors="coerce") >= float(value)]

        elif op == "<=":
            df = df[pd.to_numeric(df[field], errors="coerce") <= float(value)]

    return df


@app.post("/excel/process")
async def process_excel(
    request: Request,
    file: UploadFile = File(...),
    task_type: str = Form(...),
    filters: str = Form("[]"),
    pivot_index: str = Form(""),
    pivot_columns: str = Form(""),
    pivot_values: str = Form(""),
    agg_func: str = Form("count")
):
    file_id = str(uuid.uuid4())

    input_path = os.path.join(OUTPUT_DIR, f"{file_id}_{file.filename}")

    with open(input_path, "wb") as f:
        f.write(await file.read())

    # 读取 Excel
    df = pd.read_excel(input_path)

    # 解析筛选规则
    try:
        filter_rules = json.loads(filters)
    except Exception:
        filter_rules = []

    # 执行筛选
    df_filtered = apply_filters(df, filter_rules)

    # 根据任务类型处理
    if task_type == "filter":
        result_df = df_filtered

    elif task_type == "pivot":
        if not pivot_index or not pivot_values:
            result_df = df_filtered
        else:
            result_df = pd.pivot_table(
                df_filtered,
                index=pivot_index,
                columns=pivot_columns if pivot_columns else None,
                values=pivot_values,
                aggfunc=agg_func,
                fill_value=0
            ).reset_index()

    elif task_type == "summary":
        result_df = df_filtered.describe(include="all").reset_index()

    else:
        result_df = df_filtered

    output_filename = f"{file_id}_result.xlsx"
    output_path = os.path.join(OUTPUT_DIR, output_filename)

    result_df.to_excel(output_path, index=False)

    preview_df = result_df.head(10).fillna("")

    return {
        "status": "success",
        "original_rows": len(df),
        "filtered_rows": len(df_filtered),
        "result_rows": len(result_df),
        "columns": list(result_df.columns),
        "preview": preview_df.to_dict(orient="records"),
        "download_url": f"{str(request.base_url).rstrip('/')}/download/{output_filename}"
    }


@app.get("/download/{filename}")
async def download_file(filename: str):
    file_path = os.path.join(OUTPUT_DIR, filename)
    return FileResponse(file_path, filename=filename)