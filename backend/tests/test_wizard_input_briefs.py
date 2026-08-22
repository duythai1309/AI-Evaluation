import json

import pytest
from fastapi import HTTPException

from backend.app.builders.evaluator import LLMProviderError
from backend.app.builders.wizard.briefs import (
    _brief_seeds,
    _merge_planned_briefs,
    briefs_block,
    plan_input_briefs,
)


def test_brief_seeds_expand_slot_in_order_and_rotate_variations():
    seeds = _brief_seeds(
        [
            {"topic": "le-phi", "difficulty": "easy", "type": "single_hop", "n": 2},
            {"topic": "le-phi", "difficulty": "hard", "type": "negative", "n": 1},
        ],
        {
            "le-phi": {
                "label": "Lệ phí",
                "why": "Phân biệt mức phí có và không được tài liệu nêu.",
                "axis": "content",
            }
        },
        limit=3,
    )

    assert [brief["ordinal"] for brief in seeds] == [1, 2, 3]
    assert [brief["difficulty"] for brief in seeds] == ["easy", "easy", "hard"]
    assert len({brief["variation"]["voice"] for brief in seeds}) == 3
    assert all(brief["topic"] == "le-phi" for brief in seeds)


def test_merge_planned_briefs_never_allows_model_to_change_coverage():
    seeds = _brief_seeds(
        [{"topic": "le-phi", "difficulty": "hard", "type": "negative", "n": 1}],
        {"le-phi": {"label": "Lệ phí", "axis": "failure"}},
        limit=1,
    )
    merged = _merge_planned_briefs(
        seeds,
        {
            "briefs": [
                {
                    "ordinal": 1,
                    "topic": "topic-model-tu-doi",
                    "difficulty": "easy",
                    "type": "single_hop",
                    "scenario": "Người dùng hỏi một mức phí gần phạm vi nhưng không được công bố.",
                    "user_intent": "Muốn biết con số chính xác.",
                    "information_to_include": ["Một loại thủ tục cụ thể"],
                    "information_to_omit": ["Không nói đây là câu bẫy"],
                }
            ]
        },
    )

    assert merged[0]["topic"] == "le-phi"
    assert merged[0]["difficulty"] == "hard"
    assert merged[0]["type"] == "negative"
    assert merged[0]["scenario"].startswith("Người dùng hỏi")


def test_merge_planned_briefs_fills_missing_ordinals_with_deterministic_seed():
    seeds = _brief_seeds(
        [{"topic": "ho-so", "difficulty": "medium", "type": "single_hop", "n": 2}],
        {"ho-so": {"label": "Hồ sơ", "axis": "content"}},
        limit=2,
    )

    merged = _merge_planned_briefs(
        seeds,
        {"briefs": [{"ordinal": 1, "scenario": "Có mã hồ sơ", "user_intent": "Hỏi tiến độ"}]},
    )

    assert len(merged) == 2
    assert merged[0]["scenario"] == "Có mã hồ sơ"
    assert merged[1]["scenario"] == ""
    assert merged[1]["variation"] == seeds[1]["variation"]


def test_briefs_block_marks_internal_fields_as_non_output_data():
    block = briefs_block(
        [
            {
                "ordinal": 1,
                "scenario": "Một tình huống",
                "user_intent": "Một ý định",
                "variation": {"voice": "ngắn"},
            }
        ]
    )

    assert "không phải nội dung được phép chép nguyên văn" in block
    assert "Không trả các field scenario/user_intent/variation" in block


def test_plan_input_briefs_falls_back_without_blocking_generation(monkeypatch):
    def fail_planner(*_args, **_kwargs):
        raise LLMProviderError("provider tạm lỗi")

    monkeypatch.setattr("backend.app.builders.wizard.briefs.llm_once", fail_planner)
    briefs, warnings = plan_input_briefs(
        config=object(),
        target=None,
        payload={
            "have": 8,
            "_resolved_topic_meta": {
                "le-phi": {"label": "Lệ phí", "why": "Hỏi về chi phí", "axis": "content"}
            },
        },
        docs="",
        slot=[{"topic": "le-phi", "difficulty": "easy", "type": "single_hop", "n": 2}],
        meta={},
        ask=2,
    )

    assert len(briefs) == 2
    assert briefs[0]["topic_label"] == "Lệ phí"
    # `have=8` quay vòng về variation đầu, chứng minh phân phối tiếp nối giữa các batch.
    assert briefs[0]["variation"]["voice"] == "cụt và trực tiếp"
    assert len(warnings) == 1
    assert "coverage cũ" in warnings[0]


def test_generate_inputs_uses_planned_briefs_without_changing_api(monkeypatch):
    from backend.app.builders.wizard import briefs as brief_module
    from backend.app.builders.wizard import generate as generate_module

    prompts: list[str] = []

    def plan_once(_config, _system, _prompt):
        return json.dumps(
            {
                "briefs": [
                    {
                        "ordinal": 1,
                        "scenario": "Người dùng cần biết lệ phí của một thủ tục cụ thể.",
                        "user_intent": "Hỏi số tiền phải nộp.",
                        "information_to_include": ["Tên thủ tục"],
                        "information_to_omit": [],
                    }
                ]
            },
            ensure_ascii=False,
        )

    def generate_once(_config, _system, prompt):
        prompts.append(prompt)
        return json.dumps(
            [
                {
                    "question": "Làm giấy này hết bao nhiêu tiền?",
                    # target=None -> field_specs() rơi về schema mặc định (prompt+reference),
                    # nên reference_answer là trường bắt buộc ở pha input như mọi trường khác.
                    "reference_answer": "Lệ phí là 50.000 đồng.",
                    "tags": {
                        "topic": "le-phi",
                        "difficulty": "easy",
                        "type": "single_hop",
                    },
                }
            ],
            ensure_ascii=False,
        )

    monkeypatch.setattr(generate_module, "_model_or_422", lambda *_args: object())
    monkeypatch.setattr(generate_module.eval_target, "find_many", lambda *_args: [])
    monkeypatch.setattr(generate_module.eval_target, "merge", lambda *_args: None)
    monkeypatch.setattr(brief_module, "llm_once", plan_once)
    monkeypatch.setattr(generate_module, "llm_once", generate_once)

    result = generate_module.generate_inputs(
        slug="demo",
        evaluators=[],
        payload={
            "root_topic": "Lệ phí",
            "topics": [
                {
                    "name": "le-phi",
                    "label": "Lệ phí",
                    "why": "Hỏi chi phí của thủ tục.",
                    "axis": "content",
                }
            ],
            "spec": {
                "topics": [{"name": "le-phi", "n": 1, "kind": "content"}],
                "total": 1,
            },
            "have": 0,
            "docs": [],
        },
        slot=[{"topic": "le-phi", "difficulty": "easy", "type": "single_hop", "n": 1}],
        existing=[],
    )

    assert [item["question"] for item in result["added"]] == [
        "Làm giấy này hết bao nhiêu tiền?"
    ]
    assert result["added"][0]["id"] == "g001"
    assert "Người dùng cần biết lệ phí" in prompts[0]
    assert "Không trả các field scenario/user_intent/variation" in prompts[0]


def test_generate_inputs_rejects_contexts_evaluator_without_reference_docs(monkeypatch):
    """faithfulness/context-recall/context-relevance cần `contexts` NGUYÊN VĂN từ tài
    liệu thật — không dán tài liệu thì LLM buộc phải bịa, nên phải chặn trước khi gọi
    LLM, không chỉ chặn ở tool Evalain (data_builder_tools.py) mà cả API wizard trực
    tiếp."""
    from backend.app.builders.wizard import generate as generate_module

    def fail_if_called(*_args, **_kwargs):
        raise AssertionError("không được gọi LLM khi thiếu tài liệu tham chiếu")

    monkeypatch.setattr(generate_module, "_model_or_422", lambda *_args: object())
    monkeypatch.setattr(generate_module.eval_target, "find_many", lambda *_args: [])
    monkeypatch.setattr(
        generate_module.eval_target,
        "merge",
        lambda *_args: {
            "item_fields": [
                {"field": "question", "type": "string", "required": True},
                {"field": "contexts", "type": "list[string]", "required": True},
            ]
        },
    )
    monkeypatch.setattr(generate_module, "llm_once", fail_if_called)

    with pytest.raises(HTTPException) as exc_info:
        generate_module.generate_inputs(
            slug="demo",
            evaluators=["faithfulness"],
            payload={"root_topic": "Lệ phí", "docs": []},
            slot=[{"topic": "le-phi", "difficulty": "easy", "type": "single_hop", "n": 1}],
            existing=[],
        )

    assert exc_info.value.status_code == 422
    assert "contexts" in str(exc_info.value.detail)


def _contexts_target():
    return {
        "name": "faithfulness",
        "kind": "judge",
        "threshold": 0.75,
        "item_fields": [
            {"field": "question", "type": "string", "required": True, "desc": "Câu hỏi."},
            {
                "field": "contexts", "type": "list[string]", "required": True,
                "desc": "Đoạn tài liệu nguyên văn.",
            },
        ],
    }


def _setup_contexts_generation(monkeypatch, llm_items):
    from backend.app.builders.wizard import briefs as brief_module
    from backend.app.builders.wizard import generate as generate_module

    monkeypatch.setattr(generate_module, "_model_or_422", lambda *_args: object())
    monkeypatch.setattr(generate_module.eval_target, "find_many", lambda *_args: [])
    monkeypatch.setattr(generate_module.eval_target, "merge", lambda *_args: _contexts_target())
    monkeypatch.setattr(
        brief_module, "llm_once", lambda *_a: json.dumps({"briefs": []})
    )
    monkeypatch.setattr(
        generate_module, "llm_once", lambda *_a: json.dumps(llm_items, ensure_ascii=False)
    )
    return generate_module


def test_generate_inputs_flags_contexts_not_found_in_source_docs(monkeypatch):
    """`contexts` phải là trích NGUYÊN VĂN từ tài liệu — prompt chỉ DẶN model làm vậy,
    không ép được. Model bịa/diễn giải dù đã có tài liệu thật thì phải bị đánh dấu cho
    người duyệt, không được lặng lẽ chấp nhận."""
    generate_module = _setup_contexts_generation(
        monkeypatch,
        [
            {
                "question": "Chính sách đổi trả trong bao lâu?",
                "contexts": ["Khách hàng có thể yêu cầu bồi thường gấp đôi trong 90 ngày."],
                "tags": {"topic": "doi-tra", "difficulty": "easy", "type": "single_hop"},
            }
        ],
    )

    result = generate_module.generate_inputs(
        slug="demo",
        evaluators=["faithfulness"],
        payload={
            "root_topic": "Đổi trả",
            "docs": [
                {"name": "policy.md", "content": "Khách hàng được đổi trả trong 7 ngày."}
            ],
            "have": 0,
        },
        slot=[{"topic": "doi-tra", "difficulty": "easy", "type": "single_hop", "n": 1}],
        existing=[],
    )

    assert len(result["added"]) == 1
    assert any("không khớp chuỗi nào trong tài liệu" in w for w in result["warnings"])
    assert "g001" in next(w for w in result["warnings"] if "không khớp" in w)


def test_generate_inputs_does_not_flag_contexts_found_in_source_docs(monkeypatch):
    generate_module = _setup_contexts_generation(
        monkeypatch,
        [
            {
                "question": "Chính sách đổi trả trong bao lâu?",
                "contexts": ["Khách hàng được đổi trả trong 7 ngày."],
                "tags": {"topic": "doi-tra", "difficulty": "easy", "type": "single_hop"},
            }
        ],
    )

    result = generate_module.generate_inputs(
        slug="demo",
        evaluators=["faithfulness"],
        payload={
            "root_topic": "Đổi trả",
            "docs": [
                {"name": "policy.md", "content": "Khách hàng được đổi trả trong 7 ngày."}
            ],
            "have": 0,
        },
        slot=[{"topic": "doi-tra", "difficulty": "easy", "type": "single_hop", "n": 1}],
        existing=[],
    )

    assert len(result["added"]) == 1
    assert not any("không khớp chuỗi nào trong tài liệu" in w for w in result["warnings"])
