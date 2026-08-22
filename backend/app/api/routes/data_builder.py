"""Routes trang Data · Data Builder — sinh golden dataset theo wizard từng bước."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from ...services import data_builder as dataBuilderController
from ...schemas.builder import (
    DatasetPlanRequest,
    GenerateInputsRequest,
    ImportAssistantSessionRequest,
    RunConnectorOutputsRequest,
    SubtopicSuggestRequest,
    TopicSuggestRequest,
)

router = APIRouter()


def _user_id(request: Request) -> str:
    user = getattr(request.state, "user", None)
    if not user:
        raise HTTPException(status_code=401, detail="Chưa đăng nhập")
    return str(user["id"])


@router.get("/api/projects/{slug}/data-builder/targets", tags=["Data"])
def data_builder_targets(slug: str):
    """Các evaluator bộ dữ liệu có thể nhắm tới, kèm SCHEMA item suy từ input_variables.

    Đây là bước đầu của luồng build: chọn loại eval trước, vì nó quyết định item phải
    mang trường gì (context / key_points / expected_tools / conversation…), chủ đề nào
    cần phủ (criteria) và kiểu lỗi nào cần bắt (các mức điểm thấp của rubric).
    """
    return dataBuilderController.data_builder_targets(slug)


@router.post("/api/projects/{slug}/data-builder/topics", tags=["Data"])
def data_builder_topics(slug: str, payload: TopicSuggestRequest):
    """Đề xuất chủ đề con từ chủ đề tổng — 2 trục: mảng nội dung và kiểu lỗi cần bắt."""
    return dataBuilderController.data_builder_topics(slug, payload)


@router.post("/api/projects/{slug}/data-builder/subtopics", tags=["Data"])
def data_builder_subtopics(slug: str, payload: SubtopicSuggestRequest):
    """Tách 1 chủ đề thành chủ đề con hẹp hơn — chủ đề rộng thì model sinh loanh quanh."""
    return dataBuilderController.data_builder_subtopics(slug, payload)


@router.post("/api/projects/{slug}/data-builder/inputs", tags=["Data"])
def data_builder_inputs(slug: str, payload: GenerateInputsRequest):
    """Sinh 1 lô ĐẦU VÀO theo bảng chỉ tiêu (chưa sinh đáp án)."""
    return dataBuilderController.data_builder_inputs(slug, payload)


@router.post("/api/projects/{slug}/data-builder/connector-outputs", tags=["Data"])
def data_builder_connector_outputs(slug: str, payload: RunConnectorOutputsRequest):
    """Sinh output bằng cách gọi THẬT AI của khách hàng (connector đã khai báo ở Setup),
    không qua LLM — output là câu trả lời thật của app, không phải đáp án model bịa."""
    return dataBuilderController.data_builder_connector_outputs(slug, payload)


@router.get("/api/projects/{slug}/data-builder/assistant-sessions", tags=["Data"])
def data_builder_assistant_sessions(slug: str, request: Request):
    """Phiên Assistant của user hiện tại — nguồn nhập trajectory thật cho evaluator agentic
    (goal-completion, routing-accuracy...) thay vì gọi connector sống."""
    return dataBuilderController.data_builder_assistant_sessions(slug, _user_id(request))


@router.post(
    "/api/projects/{slug}/data-builder/assistant-sessions/{session_id}/import", tags=["Data"]
)
def data_builder_import_assistant_session(
    slug: str, session_id: str, payload: ImportAssistantSessionRequest, request: Request
):
    """1 phiên Evalain ĐÃ XONG -> NHIỀU golden item, 1 item/lượt hỏi–đáp — hình dạng
    theo evaluator đang chọn (agentic: {task, output, expected_tools}; còn lại:
    {question, output}). [] nếu phiên chưa có lượt nào xong."""
    items = dataBuilderController.data_builder_import_assistant_session(
        slug, session_id, _user_id(request), payload.evaluators
    )
    if items is None:
        raise HTTPException(
            status_code=404, detail="Phiên không tồn tại hoặc không thuộc về bạn"
        )
    return items


@router.post("/api/projects/{slug}/data-builder/plan", tags=["Data"])
def data_builder_plan(slug: str, payload: DatasetPlanRequest):
    """Kế hoạch bộ dữ liệu: chia ô (chủ đề × độ khó × loại), lô kế tiếp, nghiệm thu.

    Thuần tính toán, KHÔNG gọi LLM — FE gọi trước mỗi lô để biết cần sinh gì, và
    gọi lần cuối để lấy báo cáo đối chiếu bộ thật với kế hoạch.
    """
    return dataBuilderController.data_builder_plan(slug, payload)
