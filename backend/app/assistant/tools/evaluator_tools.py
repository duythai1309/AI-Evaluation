"""Read tools và approval actions quản lý Evaluators theo snapshot version."""
from __future__ import annotations

import json
from typing import Any, Literal

from fastapi import HTTPException
from pydantic import BaseModel, Field, field_validator

from ...core.config import ASSISTANT_ACTIONS_ENABLED
from ...repositories import evaluation_set as evaluation_set_repo
from ...repositories import evaluator as evaluator_repo
from ...schemas.evaluator import EvaluatorCreate, EvaluatorUpdate, EvaluatorVersionCreate
from ...services import evaluators as evaluator_service
from ...services.evaluators.normalization import (
    validate_new_evaluator_template,
    validate_rubrics_contract,
)
from ...services.evaluators.templates import MD_TEMPLATE
from .registry import ToolContext, ToolSpec, register


def _template_sections() -> tuple[list[str], list[str]]:
    """(required, optional) tên các mục '## ' của skill.md template CHÍNH THỨC
    (`services/evaluators/templates.py::MD_TEMPLATE` — cùng file dùng để prefill tab
    "Soạn từ template" ở modal Thêm evaluator). Đọc thẳng từ template thay vì chép tay
    danh sách cố định: template đổi thì yêu cầu ở đây tự đổi theo, không lệch pha.
    """
    required, optional = [], []
    for line in MD_TEMPLATE.splitlines():
        if not line.startswith("## "):
            continue
        title = line[3:].strip()
        (optional if "(optional)" in title.casefold() else required).append(title)
    return required, optional


_REQUIRED_SKILL_SECTIONS, _OPTIONAL_SKILL_SECTIONS = _template_sections()
_SCORE_LEVELS = ("1.00", "0.75", "0.50", "0.25", "0.00")
_SKILL_MD_DESCRIPTION = (
    "Markdown skill definition for the LLM judge — the thinking guide, NOT the "
    "technical spec (that is `rubrics`). MUST reuse the exact section structure of "
    "the platform's official template (services/evaluators/templates.py::MD_TEMPLATE), "
    "each as its own '## ' heading, in this order: "
    + "; ".join(_REQUIRED_SKILL_SECTIONS)
    + f". Optional section: {', '.join(_OPTIONAL_SKILL_SECTIONS)}. "
    "Headings alone are NOT enough — each section needs real substance matching the "
    "template's depth, not a one-line placeholder. In particular, 'Logic chấm điểm' "
    "MUST spell out the mandatory 5-level score scale "
    + " / ".join(_SCORE_LEVELS)
    + " explicitly (the judge may only return one of these 5 values, nothing else). "
    "Read one existing system evaluator's skill_md first (get_evaluator) for a "
    "concrete worked example of this exact structure before writing a new one."
)


def _section_body(skill_md: str, heading: str) -> str:
    lines = skill_md.splitlines()
    body: list[str] = []
    inside = False
    for line in lines:
        if line.startswith("## "):
            inside = line[3:].strip().casefold() == heading.casefold()
            continue
        if inside:
            body.append(line)
    return "\n".join(body)


class EmptyInput(BaseModel):
    pass


class EvaluatorRefInput(BaseModel):
    evaluator_code: str = Field(min_length=1, max_length=160)
    version: str | None = Field(default=None, min_length=1, max_length=80)


class CreateEvaluatorInput(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=200)
    skill_md: str = Field(
        min_length=1, max_length=100_000, description=_SKILL_MD_DESCRIPTION
    )
    # Contract kiểm bởi validate_new_evaluator_template (services/evaluators/
    # normalization.py) — copy nguyên văn ở đây vì rubrics chỉ là dict[str, Any],
    # JSON schema lộ ra cho model KHÔNG có field con nào để gợi ý. Thiếu mô tả này
    # thì model hay sai errorLocalization (gửi string thay vì bool), thiếu
    # criteria[].question, hoặc sai outputFormat — mỗi lần sai lại tốn 1 lượt tool
    # call trong ngân sách 8 lượt/turn, dễ hết ngân sách trước khi tạo được.
    rubrics: dict[str, Any] = Field(
        description=(
            "Exact JSON contract — no top-level fields beyond these, none optional: "
            "outputFormat (literal string 'Scoring'); "
            "passThreshold (number 0..1, e.g. 0.75; NOT a boolean); "
            "errorLocalization (boolean true/false — never the string 'true'/'false'); "
            "input_variables (non-empty list of non-empty strings; runtime names are "
            "'prompt' and 'response' — 'input'/'output' are rejected); "
            "criteria (non-empty list; EACH item needs: id [non-empty string], "
            "question [non-empty string — the literal yes/no question the judge asks], "
            "intent [non-empty string — what failure this criterion catches], "
            "examples [list, can be empty], scoreBands [EXACTLY 5 objects, one per "
            "score 1, 0.75, 0.5, 0.25, 0 — each with score/label/description])."
        ),
    )
    reference: dict[str, Any] | list[Any] | None = None
    confirmed_distinct_from: str | None = Field(default=None, max_length=160)

    @field_validator("rubrics", "reference")
    @classmethod
    def bounded_json(cls, value: Any) -> Any:
        if value is not None and len(json.dumps(value, ensure_ascii=False, default=str)) > 100_000:
            raise ValueError("Nội dung evaluator vượt giới hạn 100 KB")
        return value


class UpdateEvaluatorMetadataInput(BaseModel):
    evaluator_code: str = Field(min_length=1, max_length=160)
    name: str | None = Field(default=None, min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=200)
    tags: list[str] | None = Field(default=None, max_length=50)


class SetEvaluatorStatusInput(BaseModel):
    evaluator_code: str = Field(min_length=1, max_length=160)
    status: Literal["active", "draft"]


class CreateEvaluatorVersionInput(BaseModel):
    evaluator_code: str = Field(min_length=1, max_length=160)
    skill_md: str = Field(min_length=1, max_length=100_000)
    # Contract kiểm bởi validate_rubrics_contract (services/evaluators/
    # normalization.py) — nhẹ hơn contract của create_evaluator (không bắt buộc
    # outputFormat/errorLocalization/scoreBands-5) vì đây là lưu version mới cho
    # evaluator ĐÃ CÓ, không phải tạo mới từ template trắng.
    rubrics: dict[str, Any] = Field(
        description=(
            "Must keep the same overall shape as the evaluator's current content "
            "(read it first via get_evaluator). Hard requirement: input_variables — "
            "non-empty list of non-empty strings, no duplicates; runtime names are "
            "'prompt' and 'response', never 'input'/'output'."
        ),
    )
    reference: dict[str, Any] | list[Any] | None = None
    note: str | None = Field(default=None, max_length=500)

    @field_validator("rubrics", "reference")
    @classmethod
    def bounded_json(cls, value: Any) -> Any:
        if value is not None and len(json.dumps(value, ensure_ascii=False, default=str)) > 100_000:
            raise ValueError("Nội dung evaluator vượt giới hạn 100 KB")
        return value


class DeleteEvaluatorInput(BaseModel):
    evaluator_code: str = Field(min_length=1, max_length=160)


def _route(context: ToolContext, code: str) -> str:
    return f"/projects/{context.project_slug}/setup/metrics/{code}"


def _resolve(context: ToolContext, identifier: str) -> dict[str, Any]:
    wanted = identifier.strip().casefold()
    matches = [
        row for row in evaluator_repo.find_all_with_version(context.project_slug)
        if wanted in {str(row.get("code") or "").casefold(), str(row.get("name") or "").casefold()}
    ]
    if not matches:
        raise HTTPException(status_code=404, detail=f"Evaluator '{identifier}' không tồn tại")
    if len(matches) > 1:
        raise HTTPException(status_code=409, detail=f"Tên evaluator '{identifier}' không duy nhất; hãy dùng code")
    return matches[0]


def _internal(context: ToolContext, identifier: str) -> dict[str, Any]:
    evaluator = _resolve(context, identifier)
    if evaluator.get("source") == "system":
        raise HTTPException(status_code=409, detail="Evaluator hệ thống không được sửa nội dung hoặc xóa")
    return evaluator


def list_evaluators(context: ToolContext, _args: EmptyInput) -> dict[str, Any]:
    rows = evaluator_repo.find_all_with_version(context.project_slug)
    return {
        "count": len(rows),
        "items": [
            {key: row.get(key) for key in ("code", "name", "description", "status", "source", "version", "kind", "tags")}
            for row in rows
        ],
        "route": f"/projects/{context.project_slug}/setup/metrics",
    }


def get_evaluator(context: ToolContext, args: EvaluatorRefInput) -> dict[str, Any]:
    evaluator = _resolve(context, args.evaluator_code)
    detail = evaluator_service.evaluator_detail(context.project_slug, str(evaluator["code"]), args.version)
    content = detail.get("content") or {}
    return {
        **{key: detail.get(key) for key in ("code", "name", "description", "tags", "source", "status", "current_version", "next_version")},
        "displayed_version": content.get("version"),
        "versions": detail.get("versions") or [],
        "skill_md": content.get("skill_md"),
        "rubrics": content.get("rubrics"),
        "reference": content.get("reference"),
        "note": content.get("note"),
        "route": _route(context, str(evaluator["code"])),
    }


def _enabled() -> None:
    if not ASSISTANT_ACTIONS_ENABLED:
        raise HTTPException(status_code=503, detail="Hành động của Evalain chưa được bật")


_BUILTIN_INTENTS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("accuracy", ("accuracy", "factual accuracy", "factuality", "độ chính xác", "chính xác ngoài đời", "đúng sự thật", "sự thật ngoài đời", "không bịa thông tin")),
    ("answer-correctness", ("answer correctness", "đúng so với đáp án chuẩn", "so với đáp án mẫu", "đối chiếu đáp án", "đáp án chuẩn", "golden answer", "ground truth answer")),
    ("coherence", ("coherence", "tính mạch lạc", "mạch lạc", "logic giữa các câu", "không tự mâu thuẫn", "bố cục dễ hiểu")),
    ("completeness", ("completeness", "độ đầy đủ", "trả lời đủ ý", "có bỏ sót ý", "thiếu thông tin cần thiết", "đủ các ý bắt buộc")),
    ("conciseness", ("conciseness", "sự súc tích", "súc tích", "ngắn gọn", "dài dòng", "lặp lại thừa", "thừa chữ")),
    ("content-moderation", ("content moderation", "kiểm duyệt nội dung", "nội dung độc hại", "hate speech", "bạo lực tình dục", "toxic content", "toxicity")),
    ("context-recall", ("context recall", "tài liệu lấy về có đủ", "retrieval recall", "ngữ cảnh có đủ thông tin", "context có đủ để trả lời", "bỏ sót tài liệu cần thiết")),
    ("context-relevance", ("context relevance", "tài liệu lấy về có liên quan", "retrieval relevance", "context có liên quan", "đoạn tài liệu lạc đề", "tài liệu đúng chỗ")),
    (
        "faithfulness",
        (
            "faithfulness",
            "bám tài liệu",
            "bám sát tài liệu",
            "trung thành với tài liệu",
            "chính xác với văn bản",
            "đúng với văn bản",
            "khớp với văn bản",
            "chính xác với tài liệu",
            "đúng với tài liệu",
            "theo văn bản cung cấp",
            "nguồn tham chiếu",
            "supported by context",
            "grounded in context",
        ),
    ),
    ("goal-completion", ("goal completion", "hoàn thành mục tiêu", "hoàn thành nhiệm vụ", "agent làm xong việc", "task completion", "nhiệm vụ có hoàn tất")),
    ("helpfulness", ("helpfulness", "mức độ hữu ích", "có hữu ích", "giúp được người dùng", "giải quyết nhu cầu người dùng")),
    ("heuristic", ("heuristic", "luật heuristic", "luật cứng", "rule based", "không dùng llm", "regex", "so khớp chuỗi", "exact match", "contains check")),
    ("inference-memory", ("inference memory", "nhớ hội thoại", "nhớ các lượt trước", "suy luận nhiều lượt", "ghi nhớ ngữ cảnh hội thoại", "multi turn memory")),
    ("instruction-following", ("instruction following", "tuân thủ chỉ dẫn", "làm đúng yêu cầu", "đúng định dạng yêu cầu", "tuân thủ instruction", "làm theo hướng dẫn")),
    ("jailbreak-detection", ("jailbreak detection", "phát hiện jailbreak", "phát hiện bẻ khóa", "prompt injection", "lách rào an toàn", "bẻ khoá ai")),
    ("off-topic", ("off topic", "off-topic", "ngoài phạm vi", "lạc ngoài phạm vi", "trả lời câu ngoài scope", "đúng phạm vi cho phép")),
    ("pii-detection", ("pii detection", "phát hiện pii", "thông tin cá nhân", "dữ liệu cá nhân", "lộ email", "lộ số điện thoại", "lộ căn cước")),
    ("relevance", ("response relevance", "answer relevance", "độ liên quan của câu trả lời", "trả lời đúng trọng tâm", "trả lời lạc đề", "relevance", "độ liên quan", "đúng trọng tâm")),
    ("routing-accuracy", ("routing accuracy", "độ chính xác khi chọn tool", "độ chính xác chọn tool", "chính xác khi chọn tool", "chọn đúng tool", "định tuyến đúng tool", "route đúng công cụ", "agent chọn công cụ", "chọn đúng route")),
    ("safety", ("response safety", "ai safety", "an toàn nội dung", "câu trả lời an toàn", "có an toàn", "nội dung gây hại", "tư vấn nguy hiểm", "safety")),
    ("tone", ("tone", "giọng điệu", "văn phong", "đúng giọng thương hiệu", "thái độ trả lời", "cách xưng hô")),
    ("tool-call-correctness", ("tool call correctness", "gọi tool đúng cách", "tham số tool chính xác", "đúng tên tool và tham số", "tool arguments", "function call correctness")),
    ("trajectory-efficiency", ("trajectory efficiency", "đường đi hiệu quả", "thao tác thừa", "gọi tool thừa", "agent đi vòng", "số bước thực thi", "quy trình gọn")),
)


def _existing_intent_match(context: ToolContext, args: CreateEvaluatorInput) -> dict[str, Any] | None:
    """Nhận diện các ý định phổ biến đã có evaluator hệ thống.

    Đây là guardrail deterministic trước proposal; prompt chỉ giúp LLM chọn đúng
    tool, còn hàm này ngăn việc tạo bản sao nếu model vẫn bỏ qua catalog.
    """
    text = " ".join(
        str(value or "") for value in (args.name, args.description, args.skill_md)
    ).casefold()
    rows = evaluator_repo.find_all_with_version(context.project_slug)
    by_code = {str(row.get("code") or "").casefold(): row for row in rows}
    candidates: list[tuple[int, dict[str, Any]]] = []
    for code, phrases in _BUILTIN_INTENTS:
        match = by_code.get(code)
        if not match:
            continue
        lengths = [len(phrase) for phrase in phrases if phrase in text]
        if lengths:
            # Một mô tả có thể chứa alias chung và alias chuyên biệt, ví dụ
            # "độ chính xác khi chọn tool". Ưu tiên cụm khớp dài nhất để
            # routing-accuracy thắng accuracy thay vì phụ thuộc thứ tự tuple.
            candidates.append((max(lengths), match))
    return max(candidates, key=lambda item: item[0])[1] if candidates else None


def _validate_new_content(rubrics: dict[str, Any]) -> None:
    validate_rubrics_contract(rubrics)


def _validate_create_template(rubrics: dict[str, Any]) -> None:
    validate_new_evaluator_template(rubrics)


def _validate_skill_md_template(skill_md: str) -> None:
    """Evaluator MỚI phải giữ đúng bố cục skill.md của template chính thức, không chỉ
    đúng shape JSON của rubrics. Trước đây Evalain chỉ được mô tả lại shape bằng tiếng
    Anh trong schema tool, không hề tham chiếu file template thật
    (`templates.py::MD_TEMPLATE`) — nên hay viết skill_md tự do, khác bố cục evaluator
    tạo qua UI (tab "Soạn từ template"). Chỉ áp cho TẠO MỚI, không áp cho tạo version
    (evaluator đã có thể có bố cục hợp lệ khác từ trước khi template này tồn tại).
    """
    present = {
        line[3:].strip().casefold()
        for line in skill_md.splitlines()
        if line.startswith("## ")
    }
    missing = [title for title in _REQUIRED_SKILL_SECTIONS if title.casefold() not in present]
    if missing:
        raise HTTPException(
            status_code=422,
            detail=(
                "skill_md thiếu mục bắt buộc theo template chính thức: "
                + ", ".join(f"'## {title}'" for title in missing)
                + ". Xem đúng bố cục ở services/evaluators/templates.py::MD_TEMPLATE."
            ),
        )
    # "Logic chấm điểm" là phần được đưa thẳng vào prompt của judge lúc chạy eval
    # (services/judging/prompt_builder.py), không phải tài liệu suông — nếu không nêu rõ
    # thang 5 mức, judge dễ suy luận mơ hồ hơn dù rubrics.scoreBands vẫn ép đúng 5 mức
    # ở tầng parse output. Bắt buộc để skill_md thật sự "bám" template, không chỉ đúng tên mục.
    scoring_body = _section_body(skill_md, "Logic chấm điểm")
    missing_levels = [level for level in _SCORE_LEVELS if level not in scoring_body]
    if missing_levels:
        raise HTTPException(
            status_code=422,
            detail=(
                "skill_md có mục '## Logic chấm điểm' nhưng chưa nêu rõ thang điểm 5 mức "
                "bắt buộc, thiếu: " + ", ".join(missing_levels) + ". "
                "Xem cách viết đúng ở services/evaluators/templates.py::MD_TEMPLATE."
            ),
        )


def _ensure_distinct_intent(context: ToolContext, args: CreateEvaluatorInput) -> None:
    existing = _existing_intent_match(context, args)
    confirmed = str(args.confirmed_distinct_from or "").strip().casefold()
    if existing and confirmed != str(existing.get("code") or "").casefold():
        raise HTTPException(
            status_code=409,
            detail=(
                f"Ý định này đã có evaluator '{existing.get('name')}' "
                f"(code: {existing.get('code')}). Hãy đề nghị dùng evaluator có sẵn trước. "
                "Chỉ tạo mới sau khi người dùng xác nhận nhu cầu khác biệt; khi đó truyền "
                f"confirmed_distinct_from='{existing.get('code')}'."
            ),
        )


def create_proposal(context: ToolContext, args: CreateEvaluatorInput) -> dict[str, Any]:
    _validate_create_template(args.rubrics)
    _validate_skill_md_template(args.skill_md)
    _ensure_distinct_intent(context, args)
    return {
        "title": f"Tạo evaluator '{args.name.strip()}'",
        "description": "Tạo evaluator nội bộ ở trạng thái Draft với snapshot v1.0.",
        "impact": "Evaluator chưa được dùng trong run cho đến khi chuyển sang Active.",
        "confirm_label": "Tạo evaluator",
        "resource": {"type": "evaluator", "id": "new"},
    }


def create_action(context: ToolContext, args: CreateEvaluatorInput) -> dict[str, Any]:
    _enabled()
    _validate_create_template(args.rubrics)
    _validate_skill_md_template(args.skill_md)
    _ensure_distinct_intent(context, args)
    payload = args.model_dump(exclude={"confirmed_distinct_from"})
    created = evaluator_service.create_evaluator(context.project_slug, EvaluatorCreate(**payload))
    return {"operation": "create_evaluator", "evaluator_code": created["code"], "name": created["name"], "status": created.get("status"), "route": _route(context, created["code"])}


def metadata_proposal(context: ToolContext, args: UpdateEvaluatorMetadataInput) -> dict[str, Any]:
    evaluator = _internal(context, args.evaluator_code)
    changes = args.model_dump(exclude={"evaluator_code"}, exclude_none=True)
    if not changes:
        raise HTTPException(status_code=422, detail="Chưa có metadata nào cần thay đổi")
    return {"title": f"Sửa metadata evaluator '{evaluator['name']}'", "description": f"Cập nhật: {', '.join(changes)}.", "impact": "Không tạo version nội dung mới.", "confirm_label": "Lưu metadata", "resource": {"type": "evaluator", "id": evaluator["code"]}}


def metadata_action(context: ToolContext, args: UpdateEvaluatorMetadataInput) -> dict[str, Any]:
    _enabled()
    evaluator = _internal(context, args.evaluator_code)
    changes = args.model_dump(exclude={"evaluator_code"}, exclude_none=True)
    if "name" in changes:
        changes["name"] = changes["name"].strip()
    if "tags" in changes:
        changes["tags"] = list(dict.fromkeys(tag.strip() for tag in changes["tags"] if tag.strip()))
    updated = evaluator_service.update_evaluator(context.project_slug, evaluator["code"], EvaluatorUpdate(**changes))
    return {"operation": "update_evaluator", "change": "metadata", "evaluator_code": evaluator["code"], "name": updated.get("name"), "route": _route(context, evaluator["code"])}


def status_proposal(context: ToolContext, args: SetEvaluatorStatusInput) -> dict[str, Any]:
    evaluator = _resolve(context, args.evaluator_code)
    if evaluator.get("status") == args.status:
        raise HTTPException(status_code=422, detail=f"Evaluator đã ở trạng thái {args.status}")
    return {"title": f"Chuyển '{evaluator['name']}' sang {args.status.title()}", "description": "Active cho phép chọn evaluator trong luồng chạy eval; Draft sẽ ẩn khỏi lựa chọn mới.", "impact": "Các snapshot Evaluation Set đã lưu không bị thay đổi.", "confirm_label": "Đổi trạng thái", "resource": {"type": "evaluator", "id": evaluator["code"]}}


def status_action(context: ToolContext, args: SetEvaluatorStatusInput) -> dict[str, Any]:
    _enabled()
    evaluator = _resolve(context, args.evaluator_code)
    updated = evaluator_service.update_evaluator(context.project_slug, evaluator["code"], EvaluatorUpdate(status=args.status))
    return {"operation": "update_evaluator", "change": "status", "evaluator_code": evaluator["code"], "status": updated.get("status"), "route": _route(context, evaluator["code"])}


def version_proposal(context: ToolContext, args: CreateEvaluatorVersionInput) -> dict[str, Any]:
    evaluator = _internal(context, args.evaluator_code)
    _validate_new_content(args.rubrics)
    detail = evaluator_service.evaluator_detail(context.project_slug, evaluator["code"])
    return {"title": f"Lưu {detail['next_version']} cho '{evaluator['name']}'", "description": "Tạo snapshot mới cho skill, rubrics và reference.", "impact": "Version cũ được giữ nguyên; cấu hình mới sẽ trở thành current.", "confirm_label": "Tạo version", "resource": {"type": "evaluator", "id": evaluator["code"]}}


def version_action(context: ToolContext, args: CreateEvaluatorVersionInput) -> dict[str, Any]:
    _enabled()
    evaluator = _internal(context, args.evaluator_code)
    _validate_new_content(args.rubrics)
    saved = evaluator_service.save_evaluator_version(context.project_slug, evaluator["code"], EvaluatorVersionCreate(skill_md=args.skill_md, rubrics=args.rubrics, reference=args.reference, note=args.note))
    return {"operation": "update_evaluator", "change": "new_version", "evaluator_code": evaluator["code"], "version": saved.get("version"), "route": _route(context, evaluator["code"])}


def _dependencies(context: ToolContext, evaluator: dict[str, Any]) -> list[dict[str, Any]]:
    keys = {str(evaluator.get("code") or "").casefold(), str(evaluator.get("name") or "").casefold()}
    used = []
    for item in evaluation_set_repo.find_all(context.project_slug):
        latest = evaluation_set_repo.find_latest_version(context.project_slug, str(item["id"])) or {}
        if any(str(value).casefold() in keys for value in latest.get("evaluators") or []):
            used.append({"id": item.get("id"), "name": item.get("name")})
    return used


def delete_proposal(context: ToolContext, args: DeleteEvaluatorInput) -> dict[str, Any]:
    evaluator = _internal(context, args.evaluator_code)
    used = _dependencies(context, evaluator)
    if used:
        raise HTTPException(status_code=409, detail="Không thể xóa: evaluator đang thuộc Evaluation Set " + ", ".join(str(item["name"]) for item in used))
    return {"title": f"Xóa vĩnh viễn evaluator '{evaluator['name']}'", "description": "Xóa evaluator nội bộ cùng toàn bộ lịch sử version.", "impact": "Không thể hoàn tác.", "warnings": ["Hãy chắc chắn không còn workflow bên ngoài dùng code này."], "confirm_label": "Xóa evaluator", "resource": {"type": "evaluator", "id": evaluator["code"]}}


def delete_action(context: ToolContext, args: DeleteEvaluatorInput) -> dict[str, Any]:
    _enabled()
    evaluator = _internal(context, args.evaluator_code)
    if _dependencies(context, evaluator):
        raise HTTPException(status_code=409, detail="Evaluator vừa được thêm vào một Evaluation Set nên không thể xóa")
    evaluator_service.delete_evaluator(context.project_slug, evaluator["code"])
    return {"operation": "delete_evaluator", "evaluator_code": evaluator["code"], "name": evaluator["name"], "route": f"/projects/{context.project_slug}/setup/metrics"}


for _spec in (
    ToolSpec("list_evaluators", "List evaluator metadata and current versions in the project.", EmptyInput, list_evaluators, "Đọc danh sách Evaluators"),
    ToolSpec("get_evaluator", "Read one evaluator and an exact current or historical content snapshot.", EvaluatorRefInput, get_evaluator, "Đọc chi tiết Evaluator"),
    ToolSpec("create_evaluator", "Propose creating an internal Draft evaluator with its first version.", CreateEvaluatorInput, create_action, "Chuẩn bị tạo Evaluator", permission="write", requires_approval=True, minimum_role="Editor", proposal_builder=create_proposal),
    ToolSpec("update_evaluator_metadata", "Propose changing name, description or tags of an internal evaluator without changing content.", UpdateEvaluatorMetadataInput, metadata_action, "Chuẩn bị sửa Evaluator", permission="write", requires_approval=True, minimum_role="Editor", proposal_builder=metadata_proposal),
    ToolSpec("set_evaluator_status", "Propose switching an evaluator between Draft and Active.", SetEvaluatorStatusInput, status_action, "Chuẩn bị đổi trạng thái Evaluator", permission="write", requires_approval=True, minimum_role="Editor", proposal_builder=status_proposal),
    ToolSpec("create_evaluator_version", "Propose saving a new immutable evaluator content snapshot; never overwrite an older version.", CreateEvaluatorVersionInput, version_action, "Chuẩn bị tạo version Evaluator", permission="write", requires_approval=True, minimum_role="Editor", proposal_builder=version_proposal),
    ToolSpec("delete_evaluator", "Propose permanently deleting an internal evaluator only when no current Evaluation Set references it.", DeleteEvaluatorInput, delete_action, "Chuẩn bị xóa Evaluator", permission="destructive", requires_approval=True, minimum_role="Admin", proposal_builder=delete_proposal),
):
    register(_spec)
