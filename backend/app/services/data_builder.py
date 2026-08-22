"""Controller Data · Data Builder — sinh golden dataset theo wizard từng bước.

Toàn bộ logic (chia ô kế hoạch, gọi LLM sinh chủ đề/input/output, chuẩn hoá dữ liệu)
nằm ở backend/app/builders/golden + backend/app/builders/wizard — controller chỉ điều phối.
"""
from __future__ import annotations

from ..builders import golden as builder
from ..builders import eval_target, wizard
from ..schemas.builder import DatasetPlanRequest
from ..db import check_slug


def data_builder_targets(slug: str):
    """Catalog evaluator + schema item suy ra từ input_variables — cho màn chọn loại eval."""
    check_slug(slug)
    return eval_target.data_builder_catalog(slug)


def data_builder_topics(slug: str, payload):
    """Đề xuất chủ đề con theo 2 trục (nội dung / kiểu lỗi) từ chủ đề tổng."""
    check_slug(slug)
    return wizard.suggest_topics(slug, payload.evaluators, payload.model_dump(), payload.model)


def data_builder_subtopics(slug: str, payload):
    """Tách 1 chủ đề thành các chủ đề con hẹp hơn."""
    check_slug(slug)
    return wizard.suggest_subtopics(
        slug, payload.evaluators, payload.model_dump(),
        payload.parent, payload.count, payload.model,
    )


def data_builder_inputs(slug: str, payload):
    """Sinh 1 lô đầu vào theo bảng chỉ tiêu — chưa có đáp án."""
    check_slug(slug)
    return wizard.generate_inputs(
        slug, payload.evaluators, payload.model_dump(), payload.slot,
        payload.existing, payload.model,
    )


def data_builder_connector_outputs(slug: str, payload):
    """Sinh output bằng cách gọi THẬT AI của khách hàng (connector), không qua LLM."""
    check_slug(slug)
    return wizard.run_connector_outputs(slug, payload.evaluators, payload.connector_id, payload.items)


def data_builder_assistant_sessions(slug: str, user_id: str):
    """Phiên Assistant của user hiện tại — nguồn nhập trajectory thật cho evaluator agentic."""
    check_slug(slug)
    return wizard.list_importable_sessions(slug, user_id)


def data_builder_import_assistant_session(
    slug: str, session_id: str, user_id: str, evaluators: list[str]
):
    """1 phiên Evalain đã xong -> NHIỀU golden item (1 item/lượt), hình dạng theo
    key_field của evaluator đang chọn (agentic: task+trajectory; còn lại: question+câu
    trả lời cuối của riêng lượt đó)."""
    check_slug(slug)
    target = eval_target.merge(eval_target.find_many(slug, evaluators or []))
    key_field = eval_target.key_field(target)
    return wizard.import_session_as_items(slug, session_id, user_id, key_field)


def data_builder_plan(slug: str, payload: DatasetPlanRequest):
    """Kế hoạch + lô kế tiếp + báo cáo nghiệm thu của bộ đang build (không gọi LLM)."""
    check_slug(slug)
    return builder.plan_next(payload.spec, payload.items)
