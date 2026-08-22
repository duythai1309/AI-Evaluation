"""Read tools và approval actions dành riêng cho Evaluation Sets."""
from __future__ import annotations

import re
import unicodedata
from collections import defaultdict
from typing import Any, Literal

from fastapi import HTTPException
from pydantic import BaseModel, Field

from ...builders import eval_target
from ...core.config import ASSISTANT_ACTIONS_ENABLED
from ...repositories import dataset as dataset_repo
from ...repositories import evaluation_set as evaluation_set_repo
from ...repositories import offline_eval as offline_eval_repo
from ...repositories.online_eval import sessions as online_session_repo
from ...schemas.evaluation_set import EvaluationSetCreate, EvaluationSetUpdate
from ...services import setup as setup_service
from ...services.judging.heuristic import KNOWN_OPERATIONS
from ...services.run_eval.input_requirements import input_requirements
from .registry import ToolContext, ToolSpec, register


class EmptyInput(BaseModel):
    pass


class EvaluationSetIdInput(BaseModel):
    evaluation_set_id: str = Field(min_length=1, max_length=160)
    version: str | None = Field(default=None, min_length=1, max_length=80)


class ValidateEvaluationSetInput(BaseModel):
    evaluation_set_id: str = Field(min_length=1, max_length=160)


class RecommendEvaluationSetInput(BaseModel):
    goal: str = Field(min_length=2, max_length=2_000)
    limit: int = Field(default=5, ge=1, le=10)


class RecommendEvaluatorForDatasetInput(BaseModel):
    dataset_code: str = Field(min_length=1, max_length=160)
    limit: int = Field(default=5, ge=1, le=10)


class RecommendEvaluationSetForDatasetInput(BaseModel):
    dataset_code: str = Field(min_length=1, max_length=160)
    limit: int = Field(default=5, ge=1, le=10)


class HeuristicRuleInput(BaseModel):
    # Danh sách này phải khớp KNOWN_OPERATIONS (services/judging/heuristic.py) TRỪ
    # "custom_code" — operation đó bị chặn ở _UNSUPPORTED_HEURISTIC_OPERATIONS bên
    # dưới vì chưa có sandbox chạy code an toàn; đổi KNOWN_OPERATIONS thì sửa cả đây.
    operation: Literal[
        "equals", "contains", "icontains", "starts_with", "regex", "is_json",
        "length", "levenshtein", "bleu", "rouge", "blocklist", "language_detect",
    ]
    # score_heuristic (heuristic.py) đọc format của `reference` khác nhau tuỳ
    # operation — không có schema con nào gợi ý được, phải ghi rõ ở đây.
    reference: str = Field(
        default="",
        max_length=20_000,
        description=(
            "Format phụ thuộc operation: equals/contains/icontains/starts_with — chuỗi "
            "so khớp trực tiếp. regex — mẫu regex. length — \"min,max\" (bỏ trống 1 bên "
            "nếu không giới hạn, vd \"10,\" hoặc \",200\"). levenshtein/bleu/rouge — văn "
            "bản tham chiếu để tính độ giống, đạt/không do `threshold` quyết định, "
            "KHÔNG phải reference. blocklist — các từ cấm, cách nhau bằng dấu phẩy hoặc "
            "xuống dòng. language_detect — mã ngôn ngữ kỳ vọng, CHỈ nhận 'vi', 'en', "
            "'cjk' hoặc 'unknown'. is_json — để trống, chỉ kiểm output có phải JSON hợp "
            "lệ, chưa kiểm schema bên trong."
        ),
    )
    case_sensitive: bool = True
    threshold: float = Field(
        default=0.8, ge=0, le=1,
        description="Chỉ áp dụng cho levenshtein/bleu/rouge — ngưỡng similarity 0..1 để tính đạt/không.",
    )


class CreateEvaluationSetInput(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=2_000)
    evaluator_codes: list[str] = Field(min_length=1, max_length=50)
    heuristic_rules: dict[str, HeuristicRuleInput] = Field(default_factory=dict)


class BulkEvaluationSetItem(BaseModel):
    """Một set trong batch; dùng cùng contract với create_evaluation_set."""

    name: str = Field(min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=2_000)
    evaluator_codes: list[str] = Field(min_length=1, max_length=50)
    heuristic_rules: dict[str, HeuristicRuleInput] = Field(default_factory=dict)


class BulkCreateEvaluationSetsInput(BaseModel):
    evaluation_sets: list[BulkEvaluationSetItem] = Field(min_length=1, max_length=30)


class ChangeEvaluationSetMembersInput(BaseModel):
    evaluation_set_id: str = Field(min_length=1, max_length=160)
    evaluator_codes: list[str] = Field(min_length=1, max_length=50)
    heuristic_rules: dict[str, HeuristicRuleInput] = Field(default_factory=dict)


class CreateEvaluationSetVersionInput(BaseModel):
    evaluation_set_id: str = Field(min_length=1, max_length=160)
    name: str = Field(min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=2_000)
    evaluator_codes: list[str] = Field(min_length=1, max_length=50)
    heuristic_rules: dict[str, HeuristicRuleInput] = Field(default_factory=dict)


class DeleteEvaluationSetInput(BaseModel):
    evaluation_set_id: str = Field(min_length=1, max_length=160)


_UNSUPPORTED_HEURISTIC_OPERATIONS = {"custom_code"}
_REFERENCE_OPTIONAL_OPERATIONS = {"is_json"}


def _normalized(value: str) -> str:
    value = unicodedata.normalize("NFKD", value.casefold())
    value = "".join(char for char in value if not unicodedata.combining(char))
    return re.sub(r"[^a-z0-9]+", " ", value).strip()


def _route(context: ToolContext, set_id: str) -> str:
    return f"/projects/{context.project_slug}/setup/evaluators/{set_id}"


def _set_state(
    context: ToolContext, set_id: str, version: str | None = None
) -> dict[str, Any]:
    base = evaluation_set_repo.find_one(context.project_slug, set_id)
    if base is None:
        raise HTTPException(
            status_code=404, detail=f"Evaluation set '{set_id}' không tồn tại"
        )
    versions = evaluation_set_repo.find_versions(set_id)
    if not versions:
        raise HTTPException(
            status_code=409,
            detail=f"Evaluation set '{set_id}' chưa có version để chỉnh sửa",
        )
    current_version = str(versions[0]["version"])
    displayed_version = version or current_version
    content = evaluation_set_repo.find_version_content(set_id, displayed_version)
    if content is None:
        raise HTTPException(
            status_code=404,
            detail=(
                f"Version '{displayed_version}' không tồn tại trong evaluation set "
                f"'{set_id}'"
            ),
        )
    return {
        **base,
        "current_version": current_version,
        "displayed_version": displayed_version,
        "is_current_version": displayed_version == current_version,
        "next_version": evaluation_set_repo.next_version(current_version),
        "evaluators": [str(value) for value in (content.get("evaluators") or [])],
        "content_name": content.get("name") or base.get("name"),
        "content_description": content.get("description"),
        "heuristic_overrides": (
            content.get("heuristic_overrides")
            if isinstance(content.get("heuristic_overrides"), dict)
            else {}
        ),
        "versions": versions,
    }


def _catalog(context: ToolContext) -> list[dict[str, Any]]:
    return eval_target.catalog(context.project_slug)


def _catalog_index(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    index: dict[str, dict[str, Any]] = {}
    for row in rows:
        for key in (row.get("code"), row.get("name")):
            if key:
                index.setdefault(str(key).casefold(), row)
    return index


def _resolve_evaluators(
    context: ToolContext, identifiers: list[str]
) -> tuple[list[str], list[dict[str, Any]]]:
    rows = _catalog(context)
    index = _catalog_index(rows)
    resolved_rows: list[dict[str, Any]] = []
    unknown: list[str] = []
    seen_names: set[str] = set()
    for raw in identifiers:
        identifier = str(raw).strip()
        row = index.get(identifier.casefold()) if identifier else None
        if row is None:
            unknown.append(identifier or "(trống)")
            continue
        name = str(row.get("name") or row.get("code") or "").strip()
        if name.casefold() in seen_names:
            continue
        seen_names.add(name.casefold())
        resolved_rows.append(row)
    if unknown:
        raise HTTPException(
            status_code=422,
            detail="Evaluator không tồn tại trong project: " + ", ".join(unknown),
        )
    not_ready = [
        str(row.get("name") or row.get("code"))
        for row in resolved_rows
        if not row.get("ready")
    ]
    if not_ready:
        raise HTTPException(
            status_code=422,
            detail="Evaluator chưa có Rubrics hợp lệ: " + ", ".join(not_ready),
        )
    return [str(row.get("name") or row.get("code")) for row in resolved_rows], resolved_rows


def _ensure_name_available(
    context: ToolContext, name: str, excluding_set_id: str | None = None
) -> str:
    clean = name.strip()
    if not clean:
        raise HTTPException(status_code=422, detail="Tên Evaluation Set là bắt buộc")
    duplicate = next(
        (
            item
            for item in evaluation_set_repo.find_all(context.project_slug)
            if item.get("id") != excluding_set_id
            and str(item.get("name") or "").casefold() == clean.casefold()
        ),
        None,
    )
    if duplicate:
        raise HTTPException(
            status_code=409, detail=f"Evaluation Set '{clean}' đã tồn tại"
        )
    return clean


def _evaluator_summary(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "code": row.get("code"),
        "name": row.get("name"),
        "description": row.get("description"),
        "kind": row.get("kind"),
        "status": row.get("status"),
        "version": row.get("version"),
        "ready": bool(row.get("ready")),
        "input_variables": row.get("input_variables") or [],
        "criteria": row.get("criteria") or [],
        "evaluation_method": (
            "deterministic_rule"
            if str(row.get("kind") or "").casefold() == "heuristic"
            else "model_or_classifier"
        ),
    }


def _draft_warnings(rows: list[dict[str, Any]]) -> list[str]:
    names = [
        str(row.get("name") or row.get("code"))
        for row in rows
        if str(row.get("status") or "").casefold() != "active"
    ]
    return ["Evaluator chưa Active: " + ", ".join(names)] if names else []


def _rule_payload(value: HeuristicRuleInput | dict[str, Any]) -> dict[str, Any]:
    if isinstance(value, BaseModel):
        return value.model_dump(mode="json")
    return dict(value) if isinstance(value, dict) else {}


def _validated_heuristic_rule(
    evaluator_name: str,
    value: HeuristicRuleInput | dict[str, Any],
    *,
    required: bool,
) -> dict[str, Any] | None:
    raw = _rule_payload(value)
    operation = str(raw.get("operation") or "").strip()
    if not operation:
        if required:
            raise HTTPException(
                status_code=422,
                detail=(
                    f"Evaluator heuristic '{evaluator_name}' chưa có operation. "
                    "Hãy chọn một luật trước khi tạo proposal."
                ),
            )
        return None
    if operation not in KNOWN_OPERATIONS:
        raise HTTPException(
            status_code=422,
            detail=f"Operation '{operation}' không được hỗ trợ cho '{evaluator_name}'",
        )
    if operation in _UNSUPPORTED_HEURISTIC_OPERATIONS:
        raise HTTPException(
            status_code=422,
            detail="custom_code chưa được hỗ trợ an toàn trên server",
        )
    reference = str(raw.get("reference") or "")
    if operation not in _REFERENCE_OPTIONAL_OPERATIONS and not reference.strip():
        raise HTTPException(
            status_code=422,
            detail=(
                f"Operation '{operation}' của '{evaluator_name}' cần reference"
            ),
        )
    threshold = raw.get("threshold", 0.8)
    try:
        threshold = float(threshold)
    except (TypeError, ValueError) as exc:
        raise HTTPException(
            status_code=422,
            detail=f"Threshold của '{evaluator_name}' không hợp lệ",
        ) from exc
    if not 0 <= threshold <= 1:
        raise HTTPException(
            status_code=422,
            detail=f"Threshold của '{evaluator_name}' phải nằm trong khoảng 0–1",
        )
    return {
        "operation": operation,
        "reference": reference,
        "case_sensitive": raw.get("case_sensitive", True) is not False,
        "threshold": threshold,
    }


def _resolve_heuristic_rules(
    rows: list[dict[str, Any]],
    supplied: dict[str, HeuristicRuleInput],
    *,
    existing: dict[str, Any] | None = None,
    required_names: set[str] | None = None,
) -> dict[str, dict[str, Any]]:
    """Canonicalize rule keys to evaluator names and preserve valid snapshot rules."""
    selected_index = _catalog_index(rows)
    selected_names = {
        str(row.get("name") or row.get("code")).casefold()
        for row in rows
    }
    rules: dict[str, dict[str, Any]] = {}

    for key, value in (existing or {}).items():
        row = selected_index.get(str(key).casefold())
        if not row:
            continue
        name = str(row.get("name") or row.get("code"))
        if str(row.get("kind") or "").casefold() != "heuristic":
            continue
        rule = _validated_heuristic_rule(name, value, required=False)
        if rule:
            rules[name] = rule

    for key, value in supplied.items():
        row = selected_index.get(str(key).casefold())
        if row is None or str(row.get("name") or row.get("code")).casefold() not in selected_names:
            raise HTTPException(
                status_code=422,
                detail=f"Evaluator của luật heuristic không nằm trong set: {key}",
            )
        name = str(row.get("name") or row.get("code"))
        if str(row.get("kind") or "").casefold() != "heuristic":
            raise HTTPException(
                status_code=422,
                detail=f"Evaluator '{name}' không phải loại heuristic",
            )
        rule = _validated_heuristic_rule(name, value, required=True)
        if rule:
            rules[name] = rule

    required = {name.casefold() for name in (required_names or set())}
    for row in rows:
        if str(row.get("kind") or "").casefold() != "heuristic":
            continue
        name = str(row.get("name") or row.get("code"))
        if name.casefold() in required and name not in rules:
            _validated_heuristic_rule(name, {}, required=True)
    return rules


def _heuristic_rule_summaries(
    evaluator_rows: list[dict[str, Any]], overrides: dict[str, Any]
) -> list[dict[str, Any]]:
    summaries = []
    for row in evaluator_rows:
        if str(row.get("kind") or "").casefold() != "heuristic":
            continue
        name = str(row.get("name") or row.get("code"))
        raw = overrides.get(name) if isinstance(overrides.get(name), dict) else {}
        operation = str(raw.get("operation") or "")
        configured = operation in KNOWN_OPERATIONS - _UNSUPPORTED_HEURISTIC_OPERATIONS
        summaries.append(
            {
                "evaluator": name,
                "configured": configured,
                "status": "configured" if configured else "not_configured",
                "operation": operation or None,
                "reference": str(raw.get("reference") or ""),
                "case_sensitive": raw.get("case_sensitive", True) is not False,
                "threshold": raw.get("threshold", 0.8),
                "source": "evaluation_set_version",
            }
        )
    return summaries


def list_evaluation_sets(
    context: ToolContext, _args: EmptyInput
) -> dict[str, Any]:
    items = evaluation_set_repo.find_all(context.project_slug)
    return {
        "count": len(items),
        "items": [
            {
                "id": item.get("id"),
                "name": item.get("name"),
                "description": item.get("description"),
                "version": item.get("version"),
                "evaluator_count": item.get("evaluator_count"),
                "updated_at": item.get("updated_at"),
                "route": _route(context, str(item.get("id"))),
            }
            for item in items
        ],
    }


def get_evaluation_set(
    context: ToolContext, args: EvaluationSetIdInput
) -> dict[str, Any]:
    state = _set_state(context, args.evaluation_set_id, args.version)
    index = _catalog_index(_catalog(context))
    evaluator_details = []
    evaluator_rows = []
    for name in state["evaluators"]:
        row = index.get(name.casefold())
        if row:
            evaluator_rows.append(row)
        evaluator_details.append(
            _evaluator_summary(row)
            if row
            else {"name": name, "missing_from_project": True}
        )
    heuristic_rules = _heuristic_rule_summaries(
        evaluator_rows, state["heuristic_overrides"]
    )
    return {
        "id": state.get("id"),
        "name": state.get("content_name"),
        "description": state.get("content_description"),
        "current_version": state["current_version"],
        "displayed_version": state["displayed_version"],
        "is_current_version": state["is_current_version"],
        "next_version": state["next_version"],
        "version_count": len(state["versions"]),
        "evaluators": evaluator_details,
        "heuristic_rules": heuristic_rules,
        "screen_facts": {
            "description": state.get("content_description") or "Chưa có mô tả.",
            "metric_count": len(state["evaluators"]),
            "has_unconfigured_heuristic_rule": any(
                not rule["configured"] for rule in heuristic_rules
            ),
        },
        "route": _route(context, args.evaluation_set_id),
    }


def validate_evaluation_set(
    context: ToolContext, args: ValidateEvaluationSetInput
) -> dict[str, Any]:
    state = _set_state(context, args.evaluation_set_id)
    catalog_rows = _catalog(context)
    index = _catalog_index(catalog_rows)
    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    seen: set[str] = set()
    field_types: dict[str, set[str]] = defaultdict(set)
    evaluator_details = []
    evaluator_rows = []
    for name in state["evaluators"]:
        folded = name.casefold()
        if folded in seen:
            errors.append(
                {"code": "duplicate_evaluator", "evaluator": name}
            )
            continue
        seen.add(folded)
        row = index.get(folded)
        if row is None:
            errors.append({"code": "missing_evaluator", "evaluator": name})
            evaluator_details.append({"name": name, "missing_from_project": True})
            continue
        evaluator_details.append(_evaluator_summary(row))
        evaluator_rows.append(row)
        if not row.get("ready"):
            errors.append({"code": "missing_rubrics", "evaluator": name})
        if str(row.get("status") or "").casefold() != "active":
            warnings.append(
                {
                    "code": "evaluator_not_active",
                    "evaluator": name,
                    "status": row.get("status"),
                }
            )
        for field in row.get("item_fields") or []:
            if field.get("required") and field.get("field"):
                field_types[str(field["field"])].add(str(field.get("type") or "unknown"))
    heuristic_rules = _heuristic_rule_summaries(
        evaluator_rows, state["heuristic_overrides"]
    )
    for rule in heuristic_rules:
        if not rule["configured"]:
            errors.append(
                {
                    "code": "heuristic_rule_not_configured",
                    "evaluator": rule["evaluator"],
                }
            )
    for field, types in field_types.items():
        if len(types) > 1:
            warnings.append(
                {
                    "code": "field_type_conflict",
                    "field": field,
                    "types": sorted(types),
                }
            )
    requirements = input_requirements(context.project_slug, args.evaluation_set_id)
    return {
        "evaluation_set_id": args.evaluation_set_id,
        "name": state.get("content_name"),
        "version": state["displayed_version"],
        "valid": not errors,
        "errors": errors,
        "warnings": warnings,
        "evaluators": evaluator_details,
        "heuristic_rules": heuristic_rules,
        "requirements": requirements.get("requirements") or [],
        "heuristics": requirements.get("heuristics") or {},
        "route": _route(context, args.evaluation_set_id),
    }


_STOP_WORDS = {
    "a", "an", "and", "cho", "cua", "danh", "de", "evaluation", "gia",
    "kiem", "mot", "set", "the", "to", "toi", "tra", "va", "voi",
}


def _terms(value: str) -> set[str]:
    return {
        term
        for term in _normalized(value).split()
        if len(term) > 1 and term not in _STOP_WORDS
    }


def recommend_evaluation_set(
    context: ToolContext, args: RecommendEvaluationSetInput
) -> dict[str, Any]:
    goal_terms = _terms(args.goal)
    catalog_index = _catalog_index(_catalog(context))
    candidates = []
    for item in evaluation_set_repo.find_all(context.project_slug):
        try:
            state = _set_state(context, str(item["id"]))
        except HTTPException:
            continue
        evaluator_rows = [
            catalog_index.get(name.casefold()) for name in state["evaluators"]
        ]
        searchable_parts = [
            str(state.get("content_name") or ""),
            str(state.get("content_description") or ""),
            *state["evaluators"],
        ]
        for row in evaluator_rows:
            if not row:
                continue
            searchable_parts.extend(
                [
                    str(row.get("description") or ""),
                    str(row.get("kind") or ""),
                    " ".join(
                        f"{criterion.get('id', '')} {criterion.get('description', '')}"
                        for criterion in (row.get("criteria") or [])
                    ),
                ]
            )
        candidate_terms = _terms(" ".join(searchable_parts))
        matched = sorted(goal_terms & candidate_terms)
        score = round(len(matched) / max(1, len(goal_terms)), 4)
        candidates.append(
            {
                "id": item.get("id"),
                "name": state.get("content_name"),
                "description": state.get("content_description"),
                "version": state["current_version"],
                "evaluators": state["evaluators"],
                "relevance_score": score,
                "matched_terms": matched,
                "route": _route(context, str(item.get("id"))),
            }
        )
    candidates.sort(
        key=lambda item: (item["relevance_score"], len(item["evaluators"])),
        reverse=True,
    )
    selected = candidates[: args.limit]
    return {
        "goal": args.goal,
        "candidate_count": len(candidates),
        "confidence": (
            "medium" if selected and selected[0]["relevance_score"] >= 0.25 else "low"
        ),
        "candidates": selected,
        "note": (
            "Không có Evaluation Set nào khớp rõ; cân nhắc tạo set mới."
            if not selected or selected[0]["relevance_score"] == 0
            else "Xếp hạng dựa trên tên, mô tả, evaluator và criteria hiện có."
        ),
    }


def _dataset_columns(dataset: dict[str, Any]) -> list[str]:
    return [
        str(column.get("key") if isinstance(column, dict) else column)
        for column in (dataset.get("columns") or [])
        if str(column.get("key") if isinstance(column, dict) else column).strip()
    ]


def recommend_evaluator_for_dataset(
    context: ToolContext, args: RecommendEvaluatorForDatasetInput
) -> dict[str, Any]:
    """Xếp hạng evaluator theo mức khớp SCHEMA với dataset — không đoán ý định
    nghiệp vụ. Chỉ so field bắt buộc (item_fields[].required) với tên cột dataset
    đang có; field 'output' (câu trả lời thật của app) KHÔNG nằm trong item_fields
    vì nó luôn được map ở bước tạo Offline Run, không phải lưu sẵn trong dataset.
    """
    dataset = dataset_repo.find_one(context.project_slug, args.dataset_code)
    if dataset is None:
        raise HTTPException(
            status_code=404, detail=f"Dataset '{args.dataset_code}' không tồn tại"
        )
    columns = _dataset_columns(dataset)
    column_index = {_normalized(column) for column in columns}

    candidates = []
    for row in _catalog(context):
        if not row.get("ready"):
            continue
        required = [
            str(field.get("field"))
            for field in (row.get("item_fields") or [])
            if field.get("required")
        ]
        matched = [field for field in required if _normalized(field) in column_index]
        missing = [field for field in required if field not in matched]
        score = round(len(matched) / len(required), 4) if required else 1.0
        candidates.append(
            {
                "code": row.get("code"),
                "name": row.get("name"),
                "kind": row.get("kind"),
                "status": row.get("status"),
                "source": row.get("source"),
                "match_score": score,
                "matched_fields": matched,
                "missing_fields": missing,
                "route": f"/projects/{context.project_slug}/setup/metrics/{row.get('code')}",
            }
        )
    candidates.sort(
        key=lambda item: (item["match_score"], item["status"] == "active"),
        reverse=True,
    )
    selected = candidates[: args.limit]
    return {
        "dataset_code": dataset.get("code"),
        "dataset_name": dataset.get("name"),
        "columns": columns,
        "candidate_count": len(candidates),
        "candidates": selected,
        "note": (
            "match_score chỉ đo dataset có ĐỦ CỘT DỮ LIỆU mà evaluator cần hay không "
            "(vd reference_answer, contexts, expected_flagged) — không đánh giá evaluator "
            "có hợp mục tiêu nghiệp vụ của dataset hay không. Trước khi đề xuất, đọc thêm "
            "vài dòng mẫu (sample_dataset_rows) để xác nhận ý định thật của dataset khớp "
            "với missing_fields = [] không nghĩa là chọn đúng nhất."
        ),
    }


def recommend_evaluation_set_for_dataset(
    context: ToolContext, args: RecommendEvaluationSetForDatasetInput
) -> dict[str, Any]:
    """Xếp hạng Evaluation Set THEO SCHEMA của 1 dataset cụ thể — khác
    recommend_evaluation_set (so khớp theo mô tả mục tiêu bằng chữ, không đọc
    dataset thật). So TÊN field của mọi requirement (kể cả nguồn "input"/"expected"
    như question/task/conversation/reference_answer, không chỉ "column" như
    contexts/expected_flagged) với tên cột dataset đang có.

    Cố tình không coi input/expected là "luôn thoả được" dù Offline Run cho map tự
    do bất kỳ cột nào vào 2 vai trò đó — vì tên field ở đây còn mang THÔNG TIN HÌNH
    DẠNG cần thiết (evaluator cần "conversation" tức cần cột dạng hội thoại nhiều
    lượt, chứ không phải cột "question" dạng câu hỏi đơn thường thoả được). Bỏ qua
    tín hiệu này thì set nào cũng thoả ngang nhau, không xếp hạng được gì.

    Dùng thay vì gọi get_evaluation_set_requirements riêng cho từng set: project có
    thể có hàng chục Evaluation Set, lặp từng cái tốn hết ngân sách 8 tool-call/lượt.
    """
    dataset = dataset_repo.find_one(context.project_slug, args.dataset_code)
    if dataset is None:
        raise HTTPException(
            status_code=404, detail=f"Dataset '{args.dataset_code}' không tồn tại"
        )
    columns = _dataset_columns(dataset)
    column_index = {_normalized(column) for column in columns}

    candidates = []
    for item in evaluation_set_repo.find_all(context.project_slug):
        set_id = str(item.get("id"))
        try:
            result = input_requirements(context.project_slug, set_id)
        except HTTPException:
            continue
        needs = result["requirements"]
        matched = [
            str(r["field"]) for r in needs if _normalized(str(r["field"])) in column_index
        ]
        missing = [str(r["field"]) for r in needs if str(r["field"]) not in matched]
        score = round(len(matched) / len(needs), 4) if needs else 1.0
        unknown_evaluators = result.get("unknown_evaluators") or []
        candidates.append(
            {
                "id": item.get("id"),
                "name": result.get("set_name") or item.get("name"),
                "match_score": score,
                "matched_fields": matched,
                "missing_fields": missing,
                "unknown_evaluators": unknown_evaluators,
                "route": _route(context, set_id),
            }
        )
    candidates.sort(
        key=lambda item: (item["match_score"], -len(item["unknown_evaluators"])),
        reverse=True,
    )
    selected = candidates[: args.limit]
    return {
        "dataset_code": dataset.get("code"),
        "dataset_name": dataset.get("name"),
        "columns": columns,
        "candidate_count": len(candidates),
        "candidates": selected,
        "note": (
            "match_score đo dataset có cột TÊN KHỚP mọi field bắt buộc mà set cần hay "
            "không — kể cả field vốn thoả qua ô mapping (question/task/conversation/"
            "reference_answer), vì tên field mang thông tin hình dạng dữ liệu cần thiết. "
            "Cột đặt tên khác quy ước (vd 'prompt' thay vì 'question') vẫn map tay được ở "
            "Offline Run dù bị tính là missing ở đây — không tự nhận match_score thấp là "
            "không dùng được; đọc thêm vài dòng mẫu (sample_dataset_rows) trước khi đề xuất."
        ),
    }


def _create_plan(
    context: ToolContext,
    args: CreateEvaluationSetInput | BulkEvaluationSetItem,
    *,
    existing_names: set[str] | None = None,
) -> dict[str, Any]:
    if existing_names is None:
        name = _ensure_name_available(context, args.name)
    else:
        name = args.name.strip()
        if not name:
            raise HTTPException(status_code=422, detail="Tên Evaluation Set là bắt buộc")
        if name.casefold() in existing_names:
            raise HTTPException(
                status_code=409, detail=f"Evaluation Set '{name}' đã tồn tại"
            )
    evaluator_names, rows = _resolve_evaluators(context, args.evaluator_codes)
    heuristic_names = {
        str(row.get("name") or row.get("code"))
        for row in rows
        if str(row.get("kind") or "").casefold() == "heuristic"
    }
    heuristic_rules = _resolve_heuristic_rules(
        rows,
        args.heuristic_rules,
        required_names=heuristic_names,
    )
    return {
        "name": name,
        "description": args.description.strip() if args.description else None,
        "evaluator_names": evaluator_names,
        "rows": rows,
        "heuristic_rules": heuristic_rules,
    }


def create_evaluation_set_proposal(
    context: ToolContext, args: CreateEvaluationSetInput
) -> dict[str, Any]:
    plan = _create_plan(context, args)
    return {
        "title": f"Tạo Evaluation Set '{plan['name']}'",
        "description": (
            f"Tạo snapshot v1.0 gồm {len(plan['evaluator_names'])} evaluator: "
            + ", ".join(plan["evaluator_names"])
        ),
        "impact": "Sẽ tạo một Evaluation Set mới trong project.",
        "warnings": _draft_warnings(plan["rows"]),
        "heuristic_rules": plan["heuristic_rules"],
        "confirm_label": "Tạo Evaluation Set",
        "resource": {"type": "evaluation_set", "id": "new"},
    }


def create_evaluation_set_action(
    context: ToolContext, args: CreateEvaluationSetInput
) -> dict[str, Any]:
    if not ASSISTANT_ACTIONS_ENABLED:
        raise HTTPException(status_code=503, detail="Hành động của Evalain chưa được bật")
    plan = _create_plan(context, args)
    created = setup_service.create_evaluation_set(
        context.project_slug,
        EvaluationSetCreate(
            name=plan["name"],
            description=plan["description"],
            evaluators=plan["evaluator_names"],
            heuristic_overrides=plan["heuristic_rules"],
        ),
    )
    return {
        "operation": "create_evaluation_set",
        "evaluation_set_id": created["id"],
        "name": created["name"],
        "version": created["version"],
        "evaluator_count": created["evaluator_count"],
        "route": _route(context, str(created["id"])),
    }


def _bulk_create_plans(
    context: ToolContext, args: BulkCreateEvaluationSetsInput
) -> list[dict[str, Any]]:
    """Validate toàn bộ batch trước khi bất kỳ set nào được tạo."""
    existing_names = {
        str(item.get("name") or "").strip().casefold()
        for item in evaluation_set_repo.find_all(context.project_slug)
        if str(item.get("name") or "").strip()
    }
    batch_names: set[str] = set()
    plans: list[dict[str, Any]] = []
    for item in args.evaluation_sets:
        name = item.name.strip()
        folded = name.casefold()
        if folded in batch_names:
            raise HTTPException(
                status_code=422,
                detail=f"Tên Evaluation Set bị trùng trong batch: '{name}'",
            )
        batch_names.add(folded)
        plans.append(_create_plan(context, item, existing_names=existing_names))
    return plans


def bulk_create_evaluation_sets_proposal(
    context: ToolContext, args: BulkCreateEvaluationSetsInput
) -> dict[str, Any]:
    plans = _bulk_create_plans(context, args)
    batch_items = [
        {
            "name": plan["name"],
            "evaluator_count": len(plan["evaluator_names"]),
            "evaluators": plan["evaluator_names"][:12],
            "extra_evaluator_count": max(0, len(plan["evaluator_names"]) - 12),
            "warnings": _draft_warnings(plan["rows"]),
        }
        for plan in plans
    ]
    warning_count = sum(len(item["warnings"]) for item in batch_items)
    return {
        "title": f"Tạo {len(plans)} Evaluation Sets",
        "description": (
            f"Tạo {len(plans)} snapshot v1.0, tổng "
            f"{sum(item['evaluator_count'] for item in batch_items)} evaluator được gắn."
        ),
        "impact": "Toàn bộ batch đã được kiểm tra trước khi tạo. Mỗi set sẽ là một resource độc lập.",
        "warnings": (
            [f"{warning_count} cảnh báo evaluator Draft; xem từng set bên dưới."]
            if warning_count
            else []
        ),
        "batch_items": batch_items,
        "confirm_label": f"Tạo {len(plans)} Evaluation Sets",
        "resource": {"type": "evaluation_set_batch", "id": "new"},
    }


def bulk_create_evaluation_sets_action(
    context: ToolContext, args: BulkCreateEvaluationSetsInput
) -> dict[str, Any]:
    if not ASSISTANT_ACTIONS_ENABLED:
        raise HTTPException(status_code=503, detail="Hành động của Evalain chưa được bật")
    plans = _bulk_create_plans(context, args)
    created: list[dict[str, Any]] = []
    failed: list[dict[str, str]] = []
    for plan in plans:
        try:
            result = setup_service.create_evaluation_set(
                context.project_slug,
                EvaluationSetCreate(
                    name=plan["name"],
                    description=plan["description"],
                    evaluators=plan["evaluator_names"],
                    heuristic_overrides=plan["heuristic_rules"],
                ),
            )
            created.append(
                {
                    "id": result["id"],
                    "name": result["name"],
                    "version": result["version"],
                    "evaluator_count": result["evaluator_count"],
                    "route": _route(context, str(result["id"])),
                }
            )
        except HTTPException as exc:
            # Có thể có process khác vừa tạo cùng tên sau lúc proposal được duyệt.
            # Không rollback set đã tạo; báo cáo để user retry đúng set lỗi.
            failed.append({"name": plan["name"], "error": str(exc.detail)[:300]})
    return {
        "operation": "bulk_create_evaluation_sets",
        "requested_count": len(plans),
        "created_count": len(created),
        "failed_count": len(failed),
        "created": created,
        "failed": failed,
        "route": f"/projects/{context.project_slug}/setup/evaluators",
    }


def _add_plan(
    context: ToolContext, args: ChangeEvaluationSetMembersInput
) -> dict[str, Any]:
    state = _set_state(context, args.evaluation_set_id)
    additions, rows = _resolve_evaluators(context, args.evaluator_codes)
    existing = {name.casefold() for name in state["evaluators"]}
    new_names = [name for name in additions if name.casefold() not in existing]
    if not new_names:
        raise HTTPException(
            status_code=422, detail="Các evaluator yêu cầu đã có trong Evaluation Set"
        )
    new_keys = {name.casefold() for name in new_names}
    new_rows = [
        row
        for row in rows
        if str(row.get("name") or row.get("code")).casefold() in new_keys
    ]
    required_heuristics = {
        str(row.get("name") or row.get("code"))
        for row in new_rows
        if str(row.get("kind") or "").casefold() == "heuristic"
    }
    all_names = [*state["evaluators"], *new_names]
    all_rows_by_key = _catalog_index(_catalog(context))
    all_rows = [
        all_rows_by_key[name.casefold()]
        for name in all_names
        if name.casefold() in all_rows_by_key
    ]
    heuristic_rules = _resolve_heuristic_rules(
        all_rows,
        args.heuristic_rules,
        existing=state["heuristic_overrides"],
        required_names=required_heuristics,
    )
    return {
        "state": state,
        "added": new_names,
        "evaluators": all_names,
        "rows": new_rows,
        "heuristic_rules": heuristic_rules,
    }


def add_evaluators_proposal(
    context: ToolContext, args: ChangeEvaluationSetMembersInput
) -> dict[str, Any]:
    plan = _add_plan(context, args)
    return {
        "title": f"Thêm {len(plan['added'])} evaluator",
        "description": (
            f"Thêm {', '.join(plan['added'])} vào '{plan['state']['content_name']}' "
            f"và lưu thành {plan['state']['next_version']}."
        ),
        "impact": "Version hiện tại được giữ nguyên; run mới sẽ dùng version mới nhất.",
        "warnings": _draft_warnings(plan["rows"]),
        "heuristic_rules": plan["heuristic_rules"],
        "confirm_label": "Thêm evaluator",
        "resource": {"type": "evaluation_set", "id": args.evaluation_set_id},
    }


def add_evaluators_action(
    context: ToolContext, args: ChangeEvaluationSetMembersInput
) -> dict[str, Any]:
    if not ASSISTANT_ACTIONS_ENABLED:
        raise HTTPException(status_code=503, detail="Hành động của Evalain chưa được bật")
    plan = _add_plan(context, args)
    updated = setup_service.update_evaluation_set(
        context.project_slug,
        args.evaluation_set_id,
        EvaluationSetUpdate(
            name=str(plan["state"]["content_name"]),
            description=plan["state"]["content_description"],
            evaluators=plan["evaluators"],
            heuristic_overrides=plan["heuristic_rules"],
        ),
    )
    return {
        "operation": "update_evaluation_set",
        "change": "add_evaluators",
        "evaluation_set_id": args.evaluation_set_id,
        "name": updated["name"],
        "version": updated["version"],
        "added": plan["added"],
        "evaluator_count": len(plan["evaluators"]),
        "route": _route(context, args.evaluation_set_id),
    }


def _remove_plan(
    context: ToolContext, args: ChangeEvaluationSetMembersInput
) -> dict[str, Any]:
    state = _set_state(context, args.evaluation_set_id)
    catalog_index = _catalog_index(_catalog(context))
    current_by_name = {name.casefold(): name for name in state["evaluators"]}
    remove_names: list[str] = []
    unknown: list[str] = []
    for raw in args.evaluator_codes:
        identifier = str(raw).strip()
        current_name = current_by_name.get(identifier.casefold())
        if current_name is None:
            row = catalog_index.get(identifier.casefold())
            canonical = str(row.get("name") or row.get("code")) if row else ""
            current_name = current_by_name.get(canonical.casefold()) if canonical else None
        if current_name is None:
            unknown.append(identifier)
        elif current_name.casefold() not in {name.casefold() for name in remove_names}:
            remove_names.append(current_name)
    if unknown:
        raise HTTPException(
            status_code=422,
            detail="Evaluator không nằm trong Evaluation Set: " + ", ".join(unknown),
        )
    remove_keys = {name.casefold() for name in remove_names}
    remaining = [
        name for name in state["evaluators"] if name.casefold() not in remove_keys
    ]
    if not remaining:
        raise HTTPException(
            status_code=422,
            detail="Evaluation Set phải giữ lại ít nhất một evaluator",
        )
    remaining_keys = {name.casefold() for name in remaining}
    heuristic_rules = {
        name: rule
        for name, rule in state["heuristic_overrides"].items()
        if name.casefold() in remaining_keys and isinstance(rule, dict)
    }
    return {
        "state": state,
        "removed": remove_names,
        "evaluators": remaining,
        "heuristic_rules": heuristic_rules,
    }


def remove_evaluators_proposal(
    context: ToolContext, args: ChangeEvaluationSetMembersInput
) -> dict[str, Any]:
    plan = _remove_plan(context, args)
    return {
        "title": f"Bỏ {len(plan['removed'])} evaluator",
        "description": (
            f"Bỏ {', '.join(plan['removed'])} khỏi '{plan['state']['content_name']}' "
            f"và lưu thành {plan['state']['next_version']}."
        ),
        "impact": "Version cũ được giữ nguyên; run mới sẽ không còn chấm các evaluator này.",
        "confirm_label": "Bỏ evaluator",
        "resource": {"type": "evaluation_set", "id": args.evaluation_set_id},
    }


def remove_evaluators_action(
    context: ToolContext, args: ChangeEvaluationSetMembersInput
) -> dict[str, Any]:
    if not ASSISTANT_ACTIONS_ENABLED:
        raise HTTPException(status_code=503, detail="Hành động của Evalain chưa được bật")
    plan = _remove_plan(context, args)
    updated = setup_service.update_evaluation_set(
        context.project_slug,
        args.evaluation_set_id,
        EvaluationSetUpdate(
            name=str(plan["state"]["content_name"]),
            description=plan["state"]["content_description"],
            evaluators=plan["evaluators"],
            heuristic_overrides=plan["heuristic_rules"],
        ),
    )
    return {
        "operation": "update_evaluation_set",
        "change": "remove_evaluators",
        "evaluation_set_id": args.evaluation_set_id,
        "name": updated["name"],
        "version": updated["version"],
        "removed": plan["removed"],
        "evaluator_count": len(plan["evaluators"]),
        "route": _route(context, args.evaluation_set_id),
    }


def _version_plan(
    context: ToolContext, args: CreateEvaluationSetVersionInput
) -> dict[str, Any]:
    state = _set_state(context, args.evaluation_set_id)
    name = _ensure_name_available(context, args.name, args.evaluation_set_id)
    evaluator_names, rows = _resolve_evaluators(context, args.evaluator_codes)
    heuristic_names = {
        str(row.get("name") or row.get("code"))
        for row in rows
        if str(row.get("kind") or "").casefold() == "heuristic"
    }
    heuristic_rules = _resolve_heuristic_rules(
        rows,
        args.heuristic_rules,
        existing=state["heuristic_overrides"],
        required_names=heuristic_names,
    )
    return {
        "state": state,
        "name": name,
        "description": args.description.strip() if args.description else None,
        "evaluators": evaluator_names,
        "rows": rows,
        "heuristic_rules": heuristic_rules,
    }


def create_version_proposal(
    context: ToolContext, args: CreateEvaluationSetVersionInput
) -> dict[str, Any]:
    plan = _version_plan(context, args)
    return {
        "title": f"Lưu {plan['state']['next_version']} cho '{plan['name']}'",
        "description": (
            f"Tạo snapshot mới gồm {len(plan['evaluators'])} evaluator: "
            + ", ".join(plan["evaluators"])
        ),
        "impact": "Version hiện tại được giữ nguyên; run mới sẽ dùng snapshot mới nhất.",
        "warnings": _draft_warnings(plan["rows"]),
        "heuristic_rules": plan["heuristic_rules"],
        "confirm_label": f"Lưu {plan['state']['next_version']}",
        "resource": {"type": "evaluation_set", "id": args.evaluation_set_id},
    }


def create_version_action(
    context: ToolContext, args: CreateEvaluationSetVersionInput
) -> dict[str, Any]:
    if not ASSISTANT_ACTIONS_ENABLED:
        raise HTTPException(status_code=503, detail="Hành động của Evalain chưa được bật")
    plan = _version_plan(context, args)
    updated = setup_service.update_evaluation_set(
        context.project_slug,
        args.evaluation_set_id,
        EvaluationSetUpdate(
            name=plan["name"],
            description=plan["description"],
            evaluators=plan["evaluators"],
            heuristic_overrides=plan["heuristic_rules"],
        ),
    )
    return {
        "operation": "update_evaluation_set",
        "change": "create_version",
        "evaluation_set_id": args.evaluation_set_id,
        "name": updated["name"],
        "version": updated["version"],
        "evaluator_count": len(plan["evaluators"]),
        "route": _route(context, args.evaluation_set_id),
    }


def _evaluation_set_names(state: dict[str, Any]) -> list[str]:
    names = {
        str(value).strip()
        for value in (state.get("name"), state.get("content_name"))
        if str(value or "").strip()
    }
    set_id = str(state.get("id") or "")
    for version in state.get("versions") or []:
        content = evaluation_set_repo.find_version_content(
            set_id, str(version.get("version") or "")
        )
        name = str((content or {}).get("name") or "").strip()
        if name:
            names.add(name)
    return sorted(names)


def _delete_plan(
    context: ToolContext, args: DeleteEvaluationSetInput
) -> dict[str, Any]:
    state = _set_state(context, args.evaluation_set_id)
    set_names = _evaluation_set_names(state)
    offline_runs = offline_eval_repo.find_by_evaluation_set(
        context.project_slug, args.evaluation_set_id
    )
    online_sessions = online_session_repo.find_by_eval_set_names(
        context.project_slug, set_names
    )
    active_offline = [
        run
        for run in offline_runs
        if str(run.get("status") or "").casefold()
        in {"queued", "pending", "running"}
    ]
    if active_offline or online_sessions:
        blockers = []
        if active_offline:
            blockers.append(f"{len(active_offline)} Offline Run đang chờ/chạy")
        if online_sessions:
            blockers.append(f"{len(online_sessions)} Online Session đang tham chiếu")
        raise HTTPException(
            status_code=409,
            detail=(
                "Chưa thể xóa Evaluation Set vì còn "
                + " và ".join(blockers)
                + ". Hãy dừng hoặc đổi cấu hình các resource này trước."
            ),
        )
    return {
        "state": state,
        "set_names": set_names,
        "offline_runs": offline_runs,
        "online_sessions": online_sessions,
    }


def delete_evaluation_set_proposal(
    context: ToolContext, args: DeleteEvaluationSetInput
) -> dict[str, Any]:
    plan = _delete_plan(context, args)
    state = plan["state"]
    history_count = len(plan["offline_runs"])
    warnings = [
        "Không thể khôi phục Evaluation Set hoặc các snapshot sau khi xóa."
    ]
    if history_count:
        warnings.append(
            f"{history_count} Offline Run đã hoàn tất/failed vẫn giữ kết quả lịch sử, "
            "nhưng không thể mở lại cấu hình set đã xóa."
        )
    return {
        "title": f"Xóa vĩnh viễn Evaluation Set '{state['content_name']}'",
        "description": (
            f"Xóa set cùng toàn bộ {len(state['versions'])} version. "
            f"Set hiện có {len(state['evaluators'])} evaluator."
        ),
        "impact": "Đây là thao tác destructive và không thể hoàn tác.",
        "warnings": warnings,
        "confirm_label": "Xóa vĩnh viễn",
        "resource": {
            "type": "evaluation_set",
            "id": args.evaluation_set_id,
        },
    }


def delete_evaluation_set_action(
    context: ToolContext, args: DeleteEvaluationSetInput
) -> dict[str, Any]:
    if not ASSISTANT_ACTIONS_ENABLED:
        raise HTTPException(status_code=503, detail="Hành động của Evalain chưa được bật")
    plan = _delete_plan(context, args)
    state = plan["state"]
    setup_service.delete_evaluation_set(context.project_slug, args.evaluation_set_id)
    return {
        "operation": "delete_evaluation_set",
        "evaluation_set_id": args.evaluation_set_id,
        "name": state["content_name"],
        "deleted_version_count": len(state["versions"]),
        "historical_run_count": len(plan["offline_runs"]),
        "route": f"/projects/{context.project_slug}/setup/evaluators",
    }


for _spec in (
    ToolSpec(
        "list_evaluation_sets",
        "List Evaluation Sets in the current project with current version and evaluator count.",
        EmptyInput,
        list_evaluation_sets,
        "Đọc danh sách Evaluation Set",
    ),
    ToolSpec(
        "get_evaluation_set",
        "Read one Evaluation Set snapshot, evaluators, version metadata and exact heuristic rule status shown by the UI. Pass App Context's displayed version when available. For kind=heuristic, use heuristic_rules rather than criteria to report whether the rule is configured.",
        EvaluationSetIdInput,
        get_evaluation_set,
        "Đọc chi tiết Evaluation Set",
    ),
    ToolSpec(
        "validate_evaluation_set",
        "Validate current Evaluation Set members, rubrics, statuses, heuristic snapshot rules, field compatibility and combined input requirements.",
        ValidateEvaluationSetInput,
        validate_evaluation_set,
        "Kiểm tra Evaluation Set",
    ),
    ToolSpec(
        "recommend_evaluation_set",
        "Rank existing Evaluation Sets for a stated evaluation goal using their names, descriptions, evaluators and criteria. Do not claim high confidence when the tool reports low confidence.",
        RecommendEvaluationSetInput,
        recommend_evaluation_set,
        "Đề xuất Evaluation Set",
    ),
    ToolSpec(
        "recommend_evaluator_for_dataset",
        "Rank ready evaluators by how well a dataset's existing columns already cover each evaluator's required stored fields (e.g. reference_answer, contexts, expected_flagged). Schema match only — does not judge business intent; call sample_dataset_rows too before recommending, and never claim a candidate is the right choice from match_score alone.",
        RecommendEvaluatorForDatasetInput,
        recommend_evaluator_for_dataset,
        "Đề xuất evaluator cho Dataset",
    ),
    ToolSpec(
        "recommend_evaluation_set_for_dataset",
        "Rank ALL existing Evaluation Sets in one call by how well a dataset's column names cover every required field each set needs (including input/expected fields like question, task, conversation, reference_answer — not just dedicated columns like contexts). Use this instead of calling get_evaluation_set_requirements once per set when a project has many Evaluation Sets — that pattern burns the per-turn tool-call budget. Schema match only; call sample_dataset_rows too before recommending.",
        RecommendEvaluationSetForDatasetInput,
        recommend_evaluation_set_for_dataset,
        "Đề xuất Evaluation Set cho Dataset",
    ),
    ToolSpec(
        "create_evaluation_set",
        "Propose creating a new Evaluation Set v1.0 from evaluator codes or names. Every selected heuristic evaluator requires heuristic_rules with operation and any required reference. Always requires user approval.",
        CreateEvaluationSetInput,
        create_evaluation_set_action,
        "Chuẩn bị tạo Evaluation Set",
        permission="write",
        requires_approval=True,
        minimum_role="Editor",
        proposal_builder=create_evaluation_set_proposal,
    ),
    ToolSpec(
        "bulk_create_evaluation_sets",
        "Propose creating 1–30 new Evaluation Sets in one validated batch. Use when the user explicitly asks to create multiple sets. Every item must have a distinct name and valid evaluator codes; heuristic evaluators require their rules. Always requires one user approval.",
        BulkCreateEvaluationSetsInput,
        bulk_create_evaluation_sets_action,
        "Chuẩn bị tạo hàng loạt Evaluation Sets",
        permission="write",
        requires_approval=True,
        minimum_role="Editor",
        proposal_builder=bulk_create_evaluation_sets_proposal,
    ),
    ToolSpec(
        "add_evaluators_to_evaluation_set",
        "Propose adding evaluators to an existing Evaluation Set by creating its next immutable version. Adding a heuristic evaluator requires its heuristic_rules; existing snapshot rules are preserved.",
        ChangeEvaluationSetMembersInput,
        add_evaluators_action,
        "Chuẩn bị thêm evaluator",
        permission="write",
        requires_approval=True,
        minimum_role="Editor",
        proposal_builder=add_evaluators_proposal,
    ),
    ToolSpec(
        "remove_evaluators_from_evaluation_set",
        "Propose removing evaluators from an Evaluation Set by creating its next immutable version; at least one evaluator must remain.",
        ChangeEvaluationSetMembersInput,
        remove_evaluators_action,
        "Chuẩn bị bỏ evaluator",
        permission="write",
        requires_approval=True,
        minimum_role="Editor",
        proposal_builder=remove_evaluators_proposal,
    ),
    ToolSpec(
        "create_evaluation_set_version",
        "Propose updating/sửa/đổi an Evaluation Set by creating a complete new snapshot with name, description, full evaluator list and heuristic rules. Use this for rename, description changes, membership replacement or heuristic configuration. Read the current set first; omitted existing rules are preserved, while a new heuristic requires a rule. Always requires approval.",
        CreateEvaluationSetVersionInput,
        create_version_action,
        "Chuẩn bị lưu version Evaluation Set",
        permission="write",
        requires_approval=True,
        minimum_role="Editor",
        proposal_builder=create_version_proposal,
    ),
    ToolSpec(
        "delete_evaluation_set",
        "Propose permanently deleting an Evaluation Set and every version. Check Offline Runs and Online Sessions first; never use this for ordinary edits. Always requires explicit approval and Admin or Owner role.",
        DeleteEvaluationSetInput,
        delete_evaluation_set_action,
        "Chuẩn bị xóa Evaluation Set",
        permission="destructive",
        requires_approval=True,
        minimum_role="Admin",
        proposal_builder=delete_evaluation_set_proposal,
    ),
):
    register(_spec)
