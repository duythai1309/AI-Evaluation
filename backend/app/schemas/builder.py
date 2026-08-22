"""Schema Builder — payload chat/feedback dùng chung cho Data Builder và Evaluators Builder.

Lõi xử lý (chọn provider OpenAI/connector, giữ phiên chat, tách file build ra, lưu
feedback) nằm ở backend/app/builders/ — hai controller builder chỉ điều phối.
"""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class BuilderChatRequest(BaseModel):
    chat_id: Optional[str] = None
    message: str
    provider: Optional[str] = None  # "openai" | "connector" | None = auto
    model: Optional[str] = None  # code model trong bảng models (None = auto)
    # Data Builder: code evaluator bộ dữ liệu này nhắm tới. Nó quyết định SCHEMA của
    # item (input_variables), chủ đề cần phủ (criteria) và kiểu lỗi cần bắt
    # (rating_rubric). Chỉ có tác dụng ở lượt ĐẦU — system prompt cố định theo phiên.
    evaluator: Optional[str] = None


class WizardContext(BaseModel):
    """Ngữ cảnh chung gửi kèm MỌI lượt sinh của Data Builder dạng wizard.

    Cố ý gửi lại đầy đủ mỗi lần thay vì giữ phiên chat trong RAM: phiên bị LRU đá
    hoặc restart backend là người dùng nhận 409 giữa chừng và mất cả mẻ đang sinh.
    """

    # Nhiều evaluator (multi-select Bước 1) — FE chỉ cho chọn nhóm cùng keyField và
    # không evaluator nào bắt buộc ground-truth có cấu trúc (xem StepEvaluator.jsx),
    # nên backend gộp an toàn bằng `eval_target.merge`. 1 phần tử = hành vi cũ.
    evaluators: list[str] = Field(default_factory=list)
    app_description: Optional[str] = None
    root_topic: Optional[str] = None
    tone_spec: Optional[str] = None
    scope_spec: Optional[str] = None
    docs: list[dict] = Field(default_factory=list)  # [{name, content}]
    spec: Optional[dict] = None
    have: int = 0
    model: Optional[str] = None
    # [{name, label, why, axis}] — chủ đề đang chọn, KÈM trục và câu giải thích.
    # `spec["topics"]` chỉ mang {name, n, kind} nên tới lúc sinh thì không còn biết
    # NỘI DUNG của chủ đề là gì. Thiếu `topics` này, model nhận mỗi slug không dấu
    # ("tra loi ngoai pham vi") và phải tự đoán ý — nó đoán sai thành "câu hỏi VỀ
    # phạm vi" rồi sinh ra một câu nội dung bình thường đội lốt câu bẫy.
    topics: list[dict] = Field(default_factory=list)


class TopicSuggestRequest(WizardContext):
    count: int = 8
    # Số chủ đề TÁCH RIÊNG hai trục — xin bằng nhau thì tỷ lệ câu bẫy của bộ rơi thành
    # 50%, một con số không ai chọn. Bỏ trống thì cả hai lấy theo `count`.
    content_count: Optional[int] = None
    failure_count: Optional[int] = None


class SubtopicSuggestRequest(WizardContext):
    """Tách 1 chủ đề thành các chủ đề con hẹp hơn (nút "Thêm chủ đề con")."""

    parent: dict = Field(default_factory=dict)   # {name, label, axis}
    count: int = 4


class GenerateInputsRequest(WizardContext):
    slot: list[dict] = Field(default_factory=list)
    existing: list[str] = Field(default_factory=list)


class RunConnectorOutputsRequest(WizardContext):
    """Sinh output bằng cách gọi THẬT connector (AI của khách hàng), không qua LLM."""

    connector_id: str
    items: list[dict] = Field(default_factory=list)


class ImportAssistantSessionRequest(BaseModel):
    """Nhập 1 phiên Evalain đã xong thành 1 golden item — `evaluators` quyết định hình
    dạng item trả về (agentic: task+trajectory, còn lại: question+câu trả lời cuối)."""

    evaluators: list[str] = Field(default_factory=list)
    items: list[dict] = Field(default_factory=list)


class DatasetPlanRequest(BaseModel):
    """Tính kế hoạch/lô kế tiếp/báo cáo nghiệm thu — thuần tính toán, KHÔNG gọi LLM.

    `items` là toàn bộ item đang có ở FE (cần question + tags để đối chiếu kế hoạch).
    """

    spec: dict
    items: list[dict] = Field(default_factory=list)


class BuilderFeedbackRequest(BaseModel):
    chat_id: Optional[str] = None  # None: phiên chưa mở (vd tin chào) — vẫn lưu được
    message_index: int  # vị trí message trong hội thoại phía FE
    rating: str  # "like" | "dislike" | "none" (bỏ đánh giá)
    content: Optional[str] = None  # text câu trả lời được đánh giá (để xem lại)
