"""Service Runs/Production — datasets (MongoDB), offline-evals, online-evals."""
from __future__ import annotations

from typing import Any

from fastapi import HTTPException

from ..repositories import (
    dataset as datasetModel,
    offline_eval as offlineEvalModel,
    online_eval as onlineEvalModel,
)
from ..schemas.dataset import (
    DatasetColumnsUpdate,
    DatasetCreate,
    DatasetImport,
    DatasetMetadataUpdate,
    DatasetRowCreate,
    DatasetRowUpdate,
)
from ..db import check_slug


def _get_dataset(slug: str, code: str) -> dict[str, Any]:
    doc = datasetModel.find_one(slug, code)
    if doc is None:
        raise HTTPException(status_code=404, detail=f"Dataset '{code}' không tồn tại")
    return doc


# ---------------------------------------------------------------------------
# Datasets
# ---------------------------------------------------------------------------

def datasets(slug: str):
    check_slug(slug)
    return [datasetModel.to_public(d) for d in datasetModel.find_all(slug)]


def create_dataset(slug: str, payload: DatasetCreate):
    check_slug(slug)
    doc = datasetModel.create(slug, payload)
    if doc is None:
        raise HTTPException(status_code=409, detail=f"Code '{payload.code}' đã tồn tại")
    return datasetModel.to_public(doc)


def import_dataset(slug: str, payload: DatasetImport):
    """Bước Confirm của flow Upload Dataset — tạo Draft + bulk insert rows (MongoDB).

    FE đã parse + validate file (CSV/JSONL/JSON) ở browser; body gửi lên gồm
    columns + rows hợp lệ. Giới hạn 50k dòng (MSG02).
    """
    check_slug(slug)
    if not payload.name.strip():
        raise HTTPException(status_code=422, detail="Tên dataset là trường bắt buộc")
    if not payload.rows:
        raise HTTPException(status_code=422, detail="Dataset phải có ít nhất 1 row hợp lệ")
    if len(payload.rows) > 50_000:
        raise HTTPException(status_code=422, detail="Dataset vượt giới hạn 50k dòng (MSG02)")
    return datasetModel.to_public(datasetModel.import_rows(slug, payload))


def dataset_rows(slug: str, code: str, limit: int, offset: int):
    """Rows của dataset (data{} cột động + eval plane) — dùng cho nút Open."""
    check_slug(slug)
    doc = _get_dataset(slug, code)
    items, total = datasetModel.find_rows(slug, code, limit, offset)
    return {
        "dataset": datasetModel.to_public(doc),
        "items": items,
        "total": total,
        "limit": limit,
        "offset": offset,
    }


def create_dataset_row(slug: str, code: str, payload: DatasetRowCreate):
    """Thêm 1 row vào cuối dataset — data theo schema cột động (nút Add row)."""
    check_slug(slug)
    _get_dataset(slug, code)
    row, total = datasetModel.add_row(slug, code, payload.data)
    return {"row": row, "total": total}


def update_dataset_row(slug: str, code: str, row_id: str, payload: DatasetRowUpdate):
    """Sửa nội dung 1 row đã có (nút bút ở bảng Dataset)."""
    check_slug(slug)
    _get_dataset(slug, code)
    row = datasetModel.update_row(slug, code, row_id, payload.data)
    if row is None:
        raise HTTPException(status_code=404, detail=f"Row '{row_id}' không tồn tại")
    return {"row": row}


def delete_dataset_row(slug: str, code: str, row_id: str):
    check_slug(slug)
    _get_dataset(slug, code)
    total = datasetModel.delete_row(slug, code, row_id)
    if total is None:
        raise HTTPException(status_code=404, detail=f"Row '{row_id}' không tồn tại")
    return {"deleted": row_id, "total": total}


def update_dataset_metadata(slug: str, code: str, payload: DatasetMetadataUpdate):
    check_slug(slug)
    current = _get_dataset(slug, code)
    changes = payload.model_dump(exclude_unset=True)
    if "name" in changes:
        changes["name"] = changes["name"].strip()
    if "tags" in changes:
        changes["tags"] = list(dict.fromkeys(tag.strip() for tag in changes["tags"] if tag.strip()))
    if changes.get("status") == "published":
        if datasetModel.count_rows(slug, code) < 1:
            raise HTTPException(status_code=422, detail="Không thể publish dataset rỗng")
        if not current.get("columns"):
            raise HTTPException(status_code=422, detail="Không thể publish dataset chưa có schema")
        changes["latest_change"] = "published · snapshot v1"
    updated = datasetModel.update_metadata(slug, code, changes)
    return datasetModel.to_public(updated or current)


def update_dataset_columns(slug: str, code: str, payload: DatasetColumnsUpdate):
    """Thay toàn bộ schema cột (nút Edit columns).

    - Đổi tên (old_key → key): giữ metadata cột cũ + $rename data trong rows.
    - Cột cũ không còn trong payload: xoá khỏi schema + $unset data trong rows.
    """
    check_slug(slug)
    doc = _get_dataset(slug, code)

    keys = [c.key.strip() for c in payload.columns]
    if any(not k for k in keys):
        raise HTTPException(status_code=400, detail="Tên cột không được rỗng")
    if len(set(keys)) != len(keys):
        raise HTTPException(status_code=400, detail="Tên cột bị trùng nhau")

    old_by_key = {c["key"]: c for c in doc.get("columns", [])}
    new_cols: list[dict[str, Any]] = []
    renames: dict[str, str] = {}
    consumed: set[str] = set()
    for spec in payload.columns:
        key = spec.key.strip()
        if spec.old_key and spec.old_key in old_by_key:
            # Đổi tên: giữ nguyên metadata (role...) của cột cũ
            new_cols.append({**old_by_key[spec.old_key], "key": key})
            consumed.add(spec.old_key)
            if spec.old_key != key:
                renames[f"data.{spec.old_key}"] = f"data.{key}"
        elif key in old_by_key:
            new_cols.append(old_by_key[key])
            consumed.add(key)
        else:
            new_cols.append({"key": key})
    removed = [k for k in old_by_key if k not in consumed]

    # Hai cột đổi tên chéo nhau (a→b, b→a) không $rename được trong 1 lệnh
    if set(renames.values()) & set(renames.keys()):
        raise HTTPException(
            status_code=400, detail="Không hỗ trợ đổi tên chéo giữa hai cột trong một lần lưu"
        )

    return datasetModel.to_public(
        datasetModel.apply_columns(slug, code, new_cols, renames, removed)
    )


def dataset_versions(slug: str, code: str):
    """Danh sách version của dataset — hiện mỗi dataset có 1 version đang active."""
    check_slug(slug)
    doc = _get_dataset(slug, code)
    return [
        {
            "version": doc.get("version", "v1"),
            "latest_change": doc.get("latest_change"),
            "rows": doc.get("rows", 0),
            "stored_rows": datasetModel.count_rows(slug, code),
            "updated": doc.get("updated"),
            "current": True,
        }
    ]


def duplicate_dataset(slug: str, code: str):
    """Nhân bản dataset: copy metadata + toàn bộ rows sang code mới `<code>-copy[-n]`."""
    check_slug(slug)
    src = _get_dataset(slug, code)
    new_doc, copied_rows = datasetModel.duplicate(slug, code, src)
    return {**datasetModel.to_public(new_doc), "copied_rows": copied_rows}


def delete_dataset(slug: str, code: str):
    """Xoá dataset + toàn bộ rows của nó trên MongoDB."""
    check_slug(slug)
    _get_dataset(slug, code)
    deleted_rows = datasetModel.delete(slug, code)
    return {"deleted": code, "deleted_rows": deleted_rows}


# ---------------------------------------------------------------------------
# Danh sách run
# ---------------------------------------------------------------------------

def offline_evals(slug: str):
    check_slug(slug)
    return offlineEvalModel.find_all(slug)


def online_evals(slug: str):
    check_slug(slug)
    items = onlineEvalModel.find_runs(slug)
    counts = {
        "all": len(items),
        "done": sum(1 for x in items if x["status"] == "done"),
        "running": sum(1 for x in items if x["status"] == "running"),
        "pending": sum(1 for x in items if x["status"] == "pending"),
        "failed": sum(1 for x in items if x["status"] == "failed"),
    }
    return {"items": items, "counts": counts}


def online_eval_detail(slug: str, eval_id: str):
    """Chi tiết run và logs được đọc từ bảng online_eval_traces."""
    check_slug(slug)
    onlineEvalModel.ensure_online_columns()
    run = onlineEvalModel.find_run(slug, eval_id)
    if run is None:
        raise HTTPException(status_code=404, detail=f"Online eval '{eval_id}' không tồn tại")
    traces = onlineEvalModel.find_run_traces(eval_id)
    for trace in traces:
        # Score của mỗi row là trung bình cộng các evaluator đã chấm
        # trong criteria_scores của chính row đó. Không dùng cột score cũ
        # vì dữ liệu legacy có thể không đồng bộ.
        trace["score"] = _row_criteria_average(trace.get("criteria_scores"))
    run["traces"] = traces
    run["detail"] = _online_dashboard_from_traces(run, traces) if traces else None
    return run


def online_eval_insights(slug: str, eval_id: str):
    from .online_insights import summarize_online_run
    check_slug(slug)
    onlineEvalModel.ensure_online_columns()
    return summarize_online_run(slug, eval_id)


def _row_criteria_average(criteria_scores: object) -> float | None:
    if not isinstance(criteria_scores, dict):
        return None
    if not criteria_scores:
        return None
    values: list[float] = []
    for raw_value in criteria_scores.values():
        if raw_value is None or raw_value == "":
            values.append(0.0)
            continue
        try:
            value = float(raw_value)
        except (TypeError, ValueError):
            value = 0.0
        values.append(value)
    return round(sum(values) / len(criteria_scores), 4)


def _online_dashboard_from_traces(run: dict, traces: list[dict]) -> dict:
    """Dựng dashboard tại thời điểm đọc, không lưu JSON trùng trong online_evals."""
    total = len(traces)
    passed = sum(1 for trace in traces if trace.get("verdict") == "Đạt")
    warned = sum(1 for trace in traces if trace.get("verdict") == "Cần sửa")
    failed = total - passed - warned
    pass_rate = round(passed * 100 / total) if total else 0

    criterion_values: dict[str, list[float]] = {}
    for trace in traces:
        for key, value in (trace.get("criteria_scores") or {}).items():
            try:
                criterion_values.setdefault(key, []).append(float(value))
            except (TypeError, ValueError):
                continue

    criteria = [
        {
            "key": key,
            "score": round(sum(values) / len(values), 4),
            "tags": ["single-turn", "multi-turn"],
            "desc": "Điểm trung bình từ kết quả judge trong online_eval_traces.",
        }
        for key, values in sorted(criterion_values.items())
        if values
    ]
    # Cùng một nguồn với cột Score trong tab Logs: mỗi trace.score đã
    # được tính lại từ criteria_scores trong online_eval_detail.
    row_scores = [float(trace["score"]) for trace in traces if trace.get("score") is not None]
    avg = round(sum(row_scores) / len(row_scores), 4) if row_scores else None
    return {
        "meta": {
            "run_id": run["id"],
            "environment": run.get("source"),
            "cases": total,
            "model": "Online eval app",
            "judge": "LLM judge",
            "window": "online_eval_traces",
        },
        "insight": {
            "verdict": "Đạt" if pass_rate >= 75 else "Cần sửa",
            "headline": f"Pass rate {pass_rate}% trên {total} case",
            "narrative": "Dashboard được tổng hợp trực tiếp từ các trace đã chấm.",
            "issues_count": warned + failed,
            "actions_count": 1 if warned or failed else 0,
            "criteria_affected": ", ".join(item["key"] for item in criteria),
            "pass_rate": pass_rate,
            "pass_label": f"{passed}/{total} case đạt",
        },
        "stats": {
            "avg": avg,
            "total": total,
            "pass": passed,
            "fail": warned + failed,
            "priority": failed,
            "error": sum(1 for trace in traces if trace.get("score") is None),
        },
        "issues": [],
        "criteria": criteria,
    }


def delete_online_eval(slug: str, eval_id: str):
    check_slug(slug)
    if not onlineEvalModel.delete_run(slug, eval_id):
        raise HTTPException(status_code=404, detail=f"Online eval '{eval_id}' không tồn tại")
    return {"ok": True, "deleted": eval_id}
