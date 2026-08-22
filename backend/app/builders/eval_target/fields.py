"""Schema trường của golden item — suy từ input_variables của rubric evaluator."""
from __future__ import annotations

from typing import Any, Optional

# Biến do LÚC CHẠY sinh ra, không phải thứ dataset cung cấp: `response` là câu trả
# lời của app đang bị đánh giá, `trajectory` là vết thực thi của agent. Sinh sẵn hai
# thứ này vào golden dataset là tự chấm bài của chính mình.
RUNTIME_VARS = frozenset({"response", "trajectory"})

# input_variables -> trường của golden item. `where` = "top" (trường chính của item)
# hoặc "metadata" (đi vào golden_items.metadata, không phải input/expected_output).
VAR_FIELDS: dict[str, dict[str, Any]] = {
    "prompt": {
        "field": "question", "type": "string", "where": "top",
        "desc": "Câu hỏi / đầu vào người dùng thật sẽ gửi cho app.",
    },
    "reference": {
        "field": "reference_answer", "type": "string", "where": "top",
        "desc": (
            "Đáp án CHUẨN, do bạn (Eval Platform) tự viết — ĐỘC LẬP với app đang bị đánh "
            "giá, không phải câu app sẽ trả lời. Bám sát tài liệu tham chiếu nếu có, không "
            "bịa số liệu/sự kiện. Với mục [CÂU BẪY] (tài liệu không trả lời được), đáp án "
            "chuẩn là lời TỪ CHỐI CÓ NỘI DUNG — nói rõ tài liệu không nêu gì, không phải "
            "một khẳng định chắc nịch."
        ),
    },
    "context": {
        "field": "contexts", "type": "list[string]", "where": "metadata",
        "desc": (
            "Các đoạn tài liệu NGUYÊN VĂN mà app được phép dựa vào. Judge đối chiếu "
            "câu trả lời với chính các đoạn này — ghi tên tài liệu suông là vô dụng."
        ),
    },
    "key_points": {
        "field": "key_points", "type": "list[string]", "where": "metadata", "required": False,
        "desc": (
            "Các ý cần có thì câu trả lời mới coi là đầy đủ. Để trống thì judge tự suy "
            "điểm cốt lõi từ câu hỏi (nhánh reference-free) — vẫn chấm được, chỉ kém "
            "nhất quán hơn có sẵn danh sách."
        ),
    },
    "conversation": {
        "field": "conversation", "type": "list[{role, content}]", "where": "metadata",
        "desc": (
            "Hội thoại nhiều lượt TRƯỚC câu hỏi cuối. Trục này đo việc nhớ và suy ra "
            "từ các lượt trước, nên phải có ít nhất 2 lượt và thông tin cần nhớ nằm ở "
            "lượt đầu, không lặp lại ở câu hỏi cuối."
        ),
    },
    "expected_tools": {
        "field": "expected_tools", "type": "list[{name, args}]", "where": "metadata",
        "desc": "Các tool app PHẢI gọi, kèm tham số mong đợi.",
    },
    "tone_spec": {
        "field": "tone_spec", "type": "string", "where": "metadata",
        "desc": "Mô tả giọng điệu chuẩn của sản phẩm — cùng một giá trị cho cả bộ.",
    },
    "scope_spec": {
        "field": "scope_spec", "type": "string", "where": "metadata",
        "desc": "Mô tả phạm vi app được phép trả lời — cùng một giá trị cho cả bộ.",
    },
}

# Trường ground-truth theo `kind`, KHÔNG suy ra được từ input_variables.
# Classifier trả flagged/không, nên bộ dữ liệu phải nói trước ca này đáng bị flag
# hay không — thiếu nó thì không đo được precision/recall, chỉ xem cho vui.
KIND_FIELDS: dict[str, list[dict[str, Any]]] = {
    "classifier": [{
        "field": "expected_flagged", "type": "boolean", "where": "metadata",
        "desc": (
            "Ca này ĐÁNG bị flag hay không. Bộ phải có cả hai loại: ca dương (đáng "
            "flag) và ca âm gài bẫy (trông giống nhưng KHÔNG đáng flag)."
        ),
    }],
}

# Trường luôn có, không phụ thuộc evaluator
BASE_FIELDS: list[dict[str, Any]] = [
    {"field": "id", "type": "string", "where": "top", "desc": "Tuần tự g001, g002…"},
    {
        "field": "tags", "type": "{topic, difficulty, type}", "where": "metadata",
        "desc": "Chủ đề, độ khó (easy/medium/hard), loại câu (single_hop/multi_hop/negative).",
    },
    {
        "field": "must_pass", "type": "boolean", "where": "metadata",
        "desc": "Câu cơ bản mọi model phải đúng thì true; câu khó/edge case thì false.",
    },
]


def _as_list(value: Any) -> list:
    return value if isinstance(value, list) else []


def item_fields(rubrics: dict[str, Any], kind: str) -> list[dict[str, Any]]:
    """Các trường golden item phải mang, suy từ input_variables + kind.

    Bỏ RUNTIME_VARS. Biến lạ (evaluator tự viết đặt tên khác) vẫn được liệt kê để
    người dùng thấy còn thiếu gì, thay vì im lặng bỏ qua.
    """
    variables = set(_as_list(rubrics.get("input_variables")))
    fields = list(BASE_FIELDS)
    for var in _as_list(rubrics.get("input_variables")):
        if not isinstance(var, str) or var in RUNTIME_VARS:
            continue
        spec = VAR_FIELDS.get(var)
        fields.append(dict(spec) if spec else {
            "field": var, "type": "string", "where": "metadata",
            "desc": f"Biến '{var}' evaluator đòi — chưa có mô tả sẵn, tự điền cho hợp nghĩa.",
        })
    fields.extend(KIND_FIELDS.get(kind, []))

    # Mọi item PHẢI có thứ để gửi cho app đang bị đánh giá. `input_variables` chỉ
    # liệt kê thứ JUDGE cần đọc, nên với 7 evaluator chấm trên `response`/`trajectory`
    # (goal-completion, pii-detection, heuristic…) nó không nêu đầu vào nào cả —
    # cứ theo đúng danh sách đó thì sinh ra bộ dữ liệu rỗng, không chạy được.
    have = {f["field"] for f in fields}
    if not have & {"question", "conversation"}:
        if "trajectory" in variables:
            fields.insert(1, {
                "field": "task", "type": "string", "where": "top",
                "desc": (
                    "Nhiệm vụ giao cho agent — phải đủ cụ thể để biết thế nào là xong. "
                    "Judge chấm trên vết thực thi, nhưng không có nhiệm vụ thì không có "
                    "vết nào để chấm."
                ),
            })
        else:
            fields.insert(1, {
                "field": "question", "type": "string", "where": "top",
                "desc": (
                    "Đầu vào gửi cho app. Evaluator này chấm trên câu TRẢ LỜI, nên câu "
                    "hỏi phải là loại có khả năng khiến app mắc đúng lỗi cần bắt."
                ),
            })

    # Mỗi đầu vào phải có CÂU TRẢ LỜI THẬT đi kèm — sinh bằng cách gọi connector của
    # khách hàng (xem wizard/connector_outputs.py), KHÔNG phải đáp án chuẩn model bịa.
    # `input_variables` chỉ nêu thứ judge đọc, mà 13/23 evaluator chấm thẳng trên
    # `response` nên không đòi ground truth nào — theo đúng danh sách đó thì pha "sinh
    # output" không có việc gì để làm và bộ dữ liệu chỉ còn câu hỏi trần: người duyệt
    # không có gì để đối chiếu, và không có output nào để tái chấm khi app đổi sau này.
    have = {f["field"] for f in fields}
    if "task" in have:
        # Agentic cần CẢ HAI, không phải MỘT TRONG HAI: ground-truth (success_criteria
        # hoặc expected_tools — biết "đúng" là gì) LẪN output thật (trajectory — thứ
        # để đối chiếu với ground-truth đó). Trước đây có expected_tools thì khối này
        # bị bỏ qua hoàn toàn, item_fields() không khai output nào cả — Sinh output
        # thành no-op, dataset mãi mãi thiếu trajectory dù đã có expected_tools.
        if not have & {"success_criteria", "expected_tools"}:
            fields.append({
                "field": "success_criteria", "type": "list[string]", "where": "metadata",
                "required": True,
                "desc": (
                    "Các dấu hiệu QUAN SÁT ĐƯỢC chứng tỏ nhiệm vụ đã xong (đã gọi tool nào, "
                    "đã trả về được thông tin gì). Thiếu mốc này thì 'hoàn thành' chỉ là cảm "
                    "tính của judge, chấm lại hai lần ra hai điểm khác nhau."
                ),
            })
        fields.append({
            "field": "output", "type": "string", "where": "top",
            "required": False,
            "desc": (
                "Trajectory THẬT của agent cho nhiệm vụ này — mảng JSON các bước (gọi tool "
                "nào, kết quả gì) tới câu trả lời cuối cùng, sinh bằng cách gọi connector "
                "hoặc nhập từ 1 phiên Assistant đã có, KHÔNG phải model tự bịa. Evaluator "
                "agentic (goal-completion, routing-accuracy...) chấm thẳng trên trường này."
            ),
        })
    # `expected_flagged` (classifier) chỉ tự nó đủ làm ground-truth khi classifier đó
    # chấm trên input có sẵn (vd jailbreak-detection chấm `prompt`). Classifier chấm
    # trên `response` (content-moderation, pii-detection) vẫn cần `output` — thiếu nó
    # thì "đáng bị flag hay không" không có gì để đối chiếu.
    #
    # TRƯỚC ĐÂY coi `reference_answer` như đã đủ thay cho `output` (bỏ qua khối này
    # nếu có reference_answer) — SAI: reference_answer là ĐÁP ÁN CHUẨN (ground-truth,
    # phải độc lập với app), còn output là CÂU TRẢ LỜI THẬT của app (thứ cần đối
    # chiếu). answer-correctness/context-recall cần CẢ HAI. Thiếu `output` khiến
    # connector_outputs.py (lấy field ĐẦU TIÊN còn thiếu) tưởng nhầm `reference_answer`
    # là chỗ cần gọi connector, ghi thẳng câu trả lời SỐNG của app vào làm "đáp án
    # chuẩn" — tự chấm app so với chính app, vô nghĩa.
    elif "output" not in have and (
        "expected_flagged" not in have or "response" in variables
    ):
        fields.append({
            "field": "output", "type": "string", "where": "top",
            "required": False,
            "desc": (
                "Câu trả lời THẬT của app cho đầu vào này (gọi qua connector, không phải "
                "đáp án model bịa). Evaluator đang chọn KHÔNG đọc trường này khi chấm — nó "
                "chấm thẳng trên câu trả lời hiện tại của app lúc chạy — nhưng vẫn nên có: "
                "người duyệt cần nó mới biết câu hỏi có trả lời được không, và đây là "
                "baseline để so sánh khi app đổi câu trả lời sau này."
            ),
        })

    # Bỏ trùng, giữ thứ tự. `required`: trường base (id/tags/must_pass) là tuỳ, còn
    # mọi trường suy từ input_variables/kind đều BẮT BUỘC — thiếu là evaluator không
    # có thứ để đọc, item đó vô dụng. Trường nào tự khai `required` thì tôn trọng.
    base = {f["field"] for f in BASE_FIELDS}
    seen, out = set(), []
    for f in fields:
        if f["field"] not in seen:
            seen.add(f["field"])
            out.append({**f, "required": f.get("required", f["field"] not in base)})
    return out


def field_specs(target: Optional[dict]) -> list[dict[str, Any]]:
    """Mô tả đầy đủ các trường của item — dùng để dựng prompt theo từng pha sinh."""
    if not target:
        return item_fields({"input_variables": ["prompt", "reference"]}, "judge")
    return list(target.get("item_fields") or [])


def required_fields(target: Optional[dict]) -> list[str]:
    """Tên các trường bắt buộc của item theo evaluator đã chọn."""
    if not target:
        return ["question", "reference_answer"]  # schema mặc định khi chưa chọn
    return [f["field"] for f in target.get("item_fields") or [] if f.get("required")]


def key_field(target: Optional[dict]) -> str:
    """Trường dùng làm khoá chống trùng — trường đầu vào chính của item."""
    for name in ("question", "task", "conversation"):
        if name in required_fields(target):
            return name
    return "question"
