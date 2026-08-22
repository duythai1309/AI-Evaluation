"""Bước 5 — sinh input (chỉ các trường đầu vào, chưa có đáp án)."""
from __future__ import annotations

from typing import Optional

from fastapi import HTTPException

from .. import eval_target
from ..evaluator import LLMProviderError, llm_once
from ..golden import (
    BATCH_SIZE,
    _canonize_tags,
    _norm_question,
    _slug_key,
    _sanitize_items,
    _ungrounded_context_ids,
    target_brief,
)
from .blocks import _context_block, _docs_block, _fields_block, _slot_table
from .briefs import briefs_block, plan_input_briefs
from .fields import (
    INPUT_VOICE_RULE,
    TRAP_INPUT_RULE,
    TYPE_GLOSSARY,
    _input_fields,
    _is_trap,
    _topic_meta,
)
from .prompts import SYSTEM, _model_or_422, _parse_json


def generate_inputs(
    slug: str,
    evaluators: list[str],
    payload: dict,
    slot: list[dict],
    existing: list[str],
    model: Optional[str] = None,
) -> dict:
    """Sinh 1 lô ĐẦU VÀO theo đúng bảng chỉ tiêu, đã lọc trùng."""
    slot = [c for c in slot or [] if isinstance(c, dict) and int(c.get("n") or 0) > 0]
    if not slot:
        return {"added": [], "warnings": []}
    ask = min(sum(int(c["n"]) for c in slot), BATCH_SIZE)
    config = _model_or_422(slug, model)
    target = eval_target.merge(eval_target.find_many(slug, evaluators or []))
    # `contexts` phải là đoạn NGUYÊN VĂN trích từ tài liệu thật (xem VAR_FIELDS["context"]
    # trong eval_target/fields.py) — không có tài liệu nào để chép thì LLM buộc phải bịa,
    # y hệt lỗi "toàn bộ số liệu đều do model nghĩ ra" mà web_source.py từng ghi nhận.
    # Đường qua Evalain chat đã chặn việc này (data_builder_tools.py); chặn thêm ở đây để
    # API wizard trực tiếp (không qua chat) cũng không lọt qua được.
    if "contexts" in eval_target.required_fields(target) and not (payload.get("docs") or []):
        raise HTTPException(
            status_code=422,
            detail=(
                "Evaluator đã chọn cần trường 'contexts' (tài liệu tham chiếu) nhưng chưa "
                "có tài liệu nào được dán/upload. Dán tài liệu thật trước khi sinh dữ liệu "
                "— thiếu tài liệu thì AI phải tự bịa nội dung context, không phải trích từ "
                "nguồn thật."
            ),
        )
    docs, warnings = _docs_block(payload.get("docs") or [])

    avoid = ""
    if existing:
        listed = "\n".join(f"- {q}" for q in existing[-60:])
        avoid = f"TUYỆT ĐỐI không sinh lại (kể cả diễn đạt khác) các mục sau:\n{listed}\n\n"

    meta = _topic_meta(payload)
    has_trap = any(_is_trap(str(c["topic"]), meta) for c in slot)
    # `plan_next` luôn gom một lô theo đúng một chủ đề. Nói lại thành ràng buộc nội
    # dung rõ ràng: chỉ in bảng rồi bảo chép tags khiến model có thể gắn nhãn đúng
    # nhưng vẫn viết câu chung chung về root topic.
    batch_topic = str(slot[0]["topic"])
    batch_info = meta.get(_slug_key(batch_topic)) or {}
    batch_label = batch_info.get("label") or batch_topic
    batch_why = batch_info.get("why") or ""
    topic_guard = (
        f'RÀNG BUỘC CHỦ ĐỀ: TOÀN BỘ {ask} câu trong lượt này chỉ được hỏi về '
        f'"{batch_label}". Không được lấy một nội dung khác chỉ vì nó vẫn thuộc chủ đề '
        "tổng. Trước khi trả JSON, tự loại câu nào không thể giải thích rõ vì sao nó "
        f'thuộc đúng mảng này.{(" Phạm vi: " + batch_why) if batch_why else ""}\n\n'
    )
    # Planner nhận một lookup đã resolve theo đúng tên topic trong slot. Coverage vẫn
    # khóa ở server; bước này chỉ làm các item trong cùng ô khác nhau về scenario.
    brief_payload = {
        **payload,
        "_resolved_topic_meta": {
            str(cell.get("topic") or ""): meta.get(_slug_key(str(cell.get("topic") or ""))) or {}
            for cell in slot
        },
    }
    briefs, brief_warnings = plan_input_briefs(
        config, target, brief_payload, docs, slot, meta, ask
    )
    warnings.extend(brief_warnings)
    prompt = (
        _context_block(payload)
        + docs
        + target_brief(target)
        + f"NHIỆM VỤ: sinh ĐÚNG {ask} đầu vào MỚI theo bảng chỉ tiêu:\n"
        + _slot_table(slot, meta)
        + "\n\n"
        + topic_guard
        + briefs_block(briefs)
        + "Mỗi mục mang đúng tags của dòng nó thuộc về.\n\n"
        + TYPE_GLOSSARY
        + "\n"
        + (TRAP_INPUT_RULE + "\n" if has_trap else "")
        + _fields_block(
            _input_fields(target),
            "Ở BƯỚC NÀY CHỈ được sinh ĐÚNG các trường liệt kê dưới đây, không thêm trường nào khác:",
        )
        + avoid
        # Đặt SAU danh sách "đừng sinh lại" và ngay trước lệnh trả JSON: khối `avoid` dài
        # tới 60 dòng câu hỏi cũ, mà chúng đều mang giọng cũ — để luật giọng đứng trước nó
        # thì model đọc 60 ví dụ ngược lại rồi mới viết. Luật đứng cuối là thứ nó thấy sát
        # lúc sinh nhất.
        + INPUT_VOICE_RULE
        + "\n"
        + f'Trả về ĐÚNG một JSON array {ask} phần tử, không kèm chữ nào khác.'
    )
    try:
        data = _parse_json(llm_once(config, SYSTEM, prompt))
    except LLMProviderError as e:
        raise HTTPException(status_code=502, detail=f"LLM lỗi: {e}")
    raw = [it for it in (data if isinstance(data, list) else []) if isinstance(it, dict)]

    # Ở pha input chỉ đòi các trường đầu vào — đáp án chưa sinh nên chưa thể bắt buộc
    required = [f["field"] for f in _input_fields(target) if f.get("required")]

    # CẮT mọi trường KHÔNG thuộc pha input. Prompt đã dặn "chỉ sinh đúng các trường liệt
    # kê" nhưng đó chỉ là lời dặn, và `_sanitize_items` giữ nguyên mọi trường model trả
    # về. Model hay tự điền thêm trường ngoài danh sách — nhất là ở dòng câu bẫy, nơi
    # prompt buộc phải nói nhiều về việc tài liệu KHÔNG trả lời được, nên nó bị mồi nghĩ
    # sang đáp án và viết ra thứ như "Đã bịa số liệu." (chép lại nhãn kiểu lỗi).
    #
    # `reference_answer` KHÔNG còn nằm trong diện bị cắt: với answer-correctness/
    # context-recall nó đã có mặt trong `_input_fields(target)` (evaluator này CẦN model
    # viết đáp án chuẩn ngay từ pha input — xem docstring `_input_fields`), nên `keep` ở
    # dưới giữ đúng nó lại; với evaluator khác thì nó vẫn không nằm trong `_input_fields`
    # nên vẫn bị cắt như cũ.
    #
    # Để lọt trường THỪA (ngoài `_input_fields`) thì hỏng ÂM THẦM chứ không chỉ xấu: FE
    # chỉ gửi đi những mục CÒN THIẾU trường đáp án, nên mục đã bị điền sẵn rác sẽ được
    # bước Sinh đáp án bỏ qua hoàn toàn, và chuỗi rác đó thành đáp án chuẩn cuối cùng.
    # Cũng phá luôn lý do tách hai pha: duyệt danh sách câu hỏi TRƯỚC khi tốn tiền viết
    # đáp án cho những evaluator không cần reference_answer.
    keep = {f["field"] for f in _input_fields(target)} | {"id", "tags", "must_pass"}
    trimmed = [{k: v for k, v in it.items() if k in keep} for it in raw]

    added, stats = _sanitize_items(
        _canonize_tags(trimmed, slot, payload.get("spec")),
        seen={_norm_question(q) for q in existing or []},
        start=int(payload.get("have") or 0),
        limit=ask,
        required=required,
        key=eval_target.key_field(target),
    )

    # Prompt đã dặn `contexts` phải trích NGUYÊN VĂN từ tài liệu thật, nhưng đó chỉ là
    # lời dặn — model vẫn có thể diễn giải/bịa. Không có cách nào tự sửa (khác
    # must_contain, ở đây thiếu context đúng thì không có gì để điền thay), nên chỉ
    # đánh dấu cho người duyệt biết mục nào cần xem lại thay vì im lặng chấp nhận.
    ungrounded = _ungrounded_context_ids(added, payload.get("docs") or [])
    if ungrounded:
        shown = ", ".join(ungrounded[:8])
        more = f" và {len(ungrounded) - 8} mục khác" if len(ungrounded) > 8 else ""
        warnings.append(
            f"{len(ungrounded)} mục có 'contexts' không khớp chuỗi nào trong tài liệu bạn "
            f"đã dán ({shown}{more}) — có thể AI diễn giải/bịa thay vì trích nguyên văn, "
            "nên xem lại kỹ trước khi lưu."
        )

    return {"added": added, "stats": stats, "warnings": warnings}
