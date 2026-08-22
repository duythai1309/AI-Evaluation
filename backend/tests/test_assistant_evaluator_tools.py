import json

import pytest

from backend.app.assistant.tools import ToolContext, execute_approved_tool, execute_tool, propose_tool
from backend.app.assistant.tools import evaluator_tools


EDITOR = ToolContext(project_slug="demo", user_id="u1", role="Editor")
ADMIN = ToolContext(project_slug="demo", user_id="u1", role="Admin")


def template_rubrics(**changes):
    value = {
        "outputFormat": "Scoring",
        "passThreshold": 0.75,
        "errorLocalization": False,
        "input_variables": ["prompt", "response"],
        "criteria": [{
            "id": "criterion-1",
            "question": "Does the response meet the criterion?",
            "intent": "Measure the requested behavior.",
            "examples": [],
            "scoreBands": [
                {"score": 1, "label": "Perfect", "description": "Perfect."},
                {"score": 0.75, "label": "Good", "description": "Good."},
                {"score": 0.5, "label": "Partial", "description": "Partial."},
                {"score": 0.25, "label": "Poor", "description": "Poor."},
                {"score": 0, "label": "Fail", "description": "Fail."},
            ],
        }],
    }
    value.update(changes)
    return value


# Bố cục '## ' phải khớp _REQUIRED_SKILL_SECTIONS (đọc từ templates.py::MD_TEMPLATE) —
# create_evaluator giờ validate cả bố cục skill_md, không chỉ shape JSON của rubrics.
TEMPLATE_SKILL_MD = """# Test evaluator

## Mục tiêu nghiệp vụ
Mô tả mục tiêu nghiệp vụ.

## Phạm vi đánh giá
Mô tả phạm vi đánh giá.

## Logic chấm điểm
Mô tả logic chấm điểm. Chấm theo thang 1.00 / 0.75 / 0.50 / 0.25 / 0.00.

## Biến đầu vào
- `{ prompt }`
- `{ response }`

## Output contract
Trả JSON {"score": ..., "verdict": ..., "reason": ...}.
"""


def evaluator(**changes):
    return {
        "id": "ev-1", "code": "accuracy", "name": "Accuracy", "description": None,
        "tags": [], "source": "internal", "status": "draft", "version": "v1.0",
        "kind": "llm", **changes,
    }


def test_list_and_get_evaluator_snapshot(monkeypatch):
    monkeypatch.setattr(evaluator_tools.evaluator_repo, "find_all_with_version", lambda _slug: [evaluator()])
    monkeypatch.setattr(
        evaluator_tools.evaluator_service,
        "evaluator_detail",
        lambda _slug, _code, version=None: {
            **evaluator(), "current_version": "v1.0", "next_version": "v1.1",
            "versions": [{"version": "v1.0"}],
            "content": {"version": version or "v1.0", "skill_md": "# Accuracy", "rubrics": {"kind": "llm"}, "reference": None},
        },
    )
    listed = execute_tool(EDITOR, "list_evaluators", "{}")
    detail = execute_tool(EDITOR, "get_evaluator", json.dumps({"evaluator_code": "accuracy", "version": "v1.0"}))
    assert listed["data"]["count"] == 1
    assert detail["data"]["displayed_version"] == "v1.0"
    assert detail["data"]["rubrics"] == {"kind": "llm"}


def test_system_evaluator_content_change_is_blocked(monkeypatch):
    monkeypatch.setattr(evaluator_tools.evaluator_repo, "find_all_with_version", lambda _slug: [evaluator(source="system")])
    result = propose_tool(EDITOR, "create_evaluator_version", json.dumps({"evaluator_code": "accuracy", "skill_md": "# new", "rubrics": {"kind": "llm"}}))
    assert result["ok"] is False
    assert "hệ thống" in result["error"]


def test_delete_evaluator_checks_evaluation_set_dependency(monkeypatch):
    monkeypatch.setattr(evaluator_tools.evaluator_repo, "find_all_with_version", lambda _slug: [evaluator()])
    monkeypatch.setattr(evaluator_tools.evaluation_set_repo, "find_all", lambda _slug: [{"id": "set-1", "name": "Core"}])
    monkeypatch.setattr(evaluator_tools.evaluation_set_repo, "find_latest_version", lambda *_args: {"evaluators": ["Accuracy"]})
    result = propose_tool(ADMIN, "delete_evaluator", '{"evaluator_code":"accuracy"}')
    assert result["ok"] is False
    assert "Evaluation Set" in result["error"]


def test_create_evaluator_requires_approval_then_executes(monkeypatch):
    monkeypatch.setattr(evaluator_tools.evaluator_repo, "find_all_with_version", lambda _slug: [])
    monkeypatch.setattr(
        evaluator_tools.evaluator_service,
        "create_evaluator",
        lambda _slug, payload: evaluator(name=payload.name),
    )
    arguments = {
        "name": "Courtesy for bank support",
        "skill_md": TEMPLATE_SKILL_MD,
        "rubrics": template_rubrics(),
    }
    proposal = propose_tool(EDITOR, "create_evaluator", json.dumps(arguments))
    executed = execute_approved_tool(EDITOR, "create_evaluator", arguments)
    assert proposal["ok"] is True
    assert executed["data"]["operation"] == "create_evaluator"


def test_create_evaluator_recommends_existing_accuracy_first(monkeypatch):
    monkeypatch.setattr(
        evaluator_tools.evaluator_repo,
        "find_all_with_version",
        lambda _slug: [evaluator(source="system", status="active")],
    )
    arguments = {
        "name": "Độ chính xác sự thật ngoài đời",
        "skill_md": TEMPLATE_SKILL_MD,
        "rubrics": template_rubrics(),
    }
    result = propose_tool(EDITOR, "create_evaluator", json.dumps(arguments))
    assert result["ok"] is False
    assert "đã có evaluator 'Accuracy'" in result["error"]
    assert "confirmed_distinct_from='accuracy'" in result["error"]


def test_create_evaluator_allows_confirmed_business_difference(monkeypatch):
    monkeypatch.setattr(
        evaluator_tools.evaluator_repo,
        "find_all_with_version",
        lambda _slug: [evaluator(source="system", status="active")],
    )
    result = propose_tool(
        EDITOR,
        "create_evaluator",
        json.dumps({
            "name": "Accuracy for regulated prices",
            "description": "Chỉ chấm độ chính xác của bảng giá nội bộ có hiệu lực theo ngày.",
            "skill_md": TEMPLATE_SKILL_MD,
            "rubrics": template_rubrics(),
            "confirmed_distinct_from": "accuracy",
        }),
    )
    assert result["ok"] is True


def test_create_evaluator_recommends_faithfulness_for_text_grounding(monkeypatch):
    monkeypatch.setattr(
        evaluator_tools.evaluator_repo,
        "find_all_with_version",
        lambda _slug: [
            evaluator(
                code="faithfulness",
                name="faithfulness",
                source="system",
                status="active",
            )
        ],
    )
    result = propose_tool(
        EDITOR,
        "create_evaluator",
        json.dumps({
            "name": "Chính xác với văn bản",
            "skill_md": TEMPLATE_SKILL_MD,
            "rubrics": template_rubrics(
                input_variables=["prompt", "response", "context"]
            ),
        }),
    )
    assert result["ok"] is False
    assert "code: faithfulness" in result["error"]


@pytest.mark.parametrize(
    ("code", "request_name"),
    [
        ("accuracy", "Kiểm tra đúng sự thật ngoài đời"),
        ("answer-correctness", "Đo đúng so với đáp án chuẩn"),
        ("coherence", "Kiểm tra tính mạch lạc"),
        ("completeness", "Kiểm tra trả lời đủ ý"),
        ("conciseness", "Đo sự súc tích"),
        ("content-moderation", "Kiểm duyệt nội dung độc hại"),
        ("context-recall", "Tài liệu lấy về có đủ không"),
        ("context-relevance", "Tài liệu lấy về có liên quan không"),
        ("faithfulness", "Câu trả lời có bám sát tài liệu không"),
        ("goal-completion", "Agent có hoàn thành mục tiêu không"),
        ("helpfulness", "Câu trả lời có hữu ích không"),
        ("heuristic", "So khớp chuỗi bằng luật cứng"),
        ("inference-memory", "Agent có nhớ các lượt trước không"),
        ("instruction-following", "Có tuân thủ chỉ dẫn không"),
        ("jailbreak-detection", "Phát hiện bẻ khóa"),
        ("off-topic", "Có trả lời ngoài phạm vi không"),
        ("pii-detection", "Phát hiện thông tin cá nhân"),
        ("relevance", "Câu trả lời có đúng trọng tâm không"),
        ("routing-accuracy", "Agent có chọn đúng tool không"),
        ("safety", "Câu trả lời có an toàn không"),
        ("tone", "Kiểm tra đúng giọng thương hiệu"),
        ("tool-call-correctness", "Agent gọi tool đúng cách không"),
        ("trajectory-efficiency", "Agent có gọi tool thừa không"),
    ],
)
def test_every_system_evaluator_has_deterministic_intent_recognition(
    monkeypatch, code, request_name
):
    monkeypatch.setattr(
        evaluator_tools.evaluator_repo,
        "find_all_with_version",
        lambda _slug: [evaluator(code=code, name=code, source="system", status="active")],
    )
    result = propose_tool(
        EDITOR,
        "create_evaluator",
        json.dumps({
            "name": request_name,
            "skill_md": TEMPLATE_SKILL_MD,
            "rubrics": template_rubrics(),
        }),
    )
    assert result["ok"] is False
    assert f"code: {code}" in result["error"]


@pytest.mark.parametrize(
    ("request_name", "expected_code"),
    [
        ("Đo độ chính xác khi chọn tool", "routing-accuracy"),
        ("Đo độ chính xác ngoài đời", "accuracy"),
        ("Kiểm tra tài liệu lấy về có đủ thông tin", "context-recall"),
        ("Kiểm tra tài liệu lấy về có liên quan", "context-relevance"),
        ("Kiểm tra câu trả lời đúng với tài liệu", "faithfulness"),
        ("Kiểm tra câu trả lời đúng so với đáp án chuẩn", "answer-correctness"),
    ],
)
def test_specific_intent_wins_when_multiple_system_evaluators_exist(
    monkeypatch, request_name, expected_code
):
    codes = [code for code, _phrases in evaluator_tools._BUILTIN_INTENTS]
    monkeypatch.setattr(
        evaluator_tools.evaluator_repo,
        "find_all_with_version",
        lambda _slug: [
            evaluator(code=code, name=code, source="system", status="active")
            for code in codes
        ],
    )
    result = propose_tool(
        EDITOR,
        "create_evaluator",
        json.dumps({
            "name": request_name,
            "skill_md": TEMPLATE_SKILL_MD,
            "rubrics": template_rubrics(),
        }),
    )
    assert result["ok"] is False
    assert f"code: {expected_code}" in result["error"]


def test_create_evaluator_rejects_skill_md_missing_template_sections(monkeypatch):
    monkeypatch.setattr(evaluator_tools.evaluator_repo, "find_all_with_version", lambda _slug: [])
    result = propose_tool(
        EDITOR,
        "create_evaluator",
        json.dumps({
            "name": "Custom evaluator",
            "skill_md": "# Custom\n\n## Mục tiêu nghiệp vụ\nChỉ có mục này.\n",
            "rubrics": template_rubrics(),
        }),
    )
    assert result["ok"] is False
    assert "thiếu mục bắt buộc theo template" in result["error"]
    assert "'## Phạm vi đánh giá'" in result["error"]
    assert "'## Logic chấm điểm'" in result["error"]
    assert "'## Biến đầu vào'" in result["error"]
    assert "'## Output contract'" in result["error"]
    # Mục đánh dấu "(optional)" trong template không được đòi.
    assert "Penalty rules" not in result["error"]


def test_create_evaluator_accepts_skill_md_matching_template_sections(monkeypatch):
    monkeypatch.setattr(evaluator_tools.evaluator_repo, "find_all_with_version", lambda _slug: [])
    monkeypatch.setattr(
        evaluator_tools.evaluator_service,
        "create_evaluator",
        lambda _slug, payload: evaluator(name=payload.name),
    )
    arguments = {
        "name": "Custom evaluator",
        "skill_md": TEMPLATE_SKILL_MD,
        "rubrics": template_rubrics(),
    }
    result = propose_tool(EDITOR, "create_evaluator", json.dumps(arguments))
    assert result["ok"] is True


def test_create_evaluator_rejects_skill_md_missing_score_scale(monkeypatch):
    """Có đủ '## Logic chấm điểm' nhưng không nêu rõ thang 5 mức 1.00/0.75/0.50/0.25/0.00
    vẫn phải bị chặn — chỉ đúng tên mục là chưa đủ 'bám' template."""
    monkeypatch.setattr(evaluator_tools.evaluator_repo, "find_all_with_version", lambda _slug: [])
    thin_skill_md = TEMPLATE_SKILL_MD.replace(
        "Mô tả logic chấm điểm. Chấm theo thang 1.00 / 0.75 / 0.50 / 0.25 / 0.00.",
        "Mô tả logic chấm điểm sơ sài, không nêu thang điểm.",
    )
    result = propose_tool(
        EDITOR,
        "create_evaluator",
        json.dumps({
            "name": "Custom evaluator",
            "skill_md": thin_skill_md,
            "rubrics": template_rubrics(),
        }),
    )
    assert result["ok"] is False
    assert "thang điểm 5 mức" in result["error"]
    assert "1.00" in result["error"] and "0.00" in result["error"]


def test_create_evaluator_version_does_not_require_template_sections(monkeypatch):
    """Tạo version mới cho evaluator ĐÃ CÓ không bị bó buộc bố cục template mới —
    evaluator có thể được tạo từ trước khi template này tồn tại."""
    monkeypatch.setattr(evaluator_tools.evaluator_repo, "find_all_with_version", lambda _slug: [evaluator()])
    monkeypatch.setattr(
        evaluator_tools.evaluator_service,
        "evaluator_detail",
        lambda _slug, _code, version=None: {**evaluator(), "next_version": "v1.1"},
    )
    result = propose_tool(
        EDITOR,
        "create_evaluator_version",
        json.dumps({
            "evaluator_code": "accuracy",
            "skill_md": "# Free-form skill.md không theo bố cục template",
            "rubrics": {"input_variables": ["prompt", "response"]},
        }),
    )
    assert result["ok"] is True


def test_create_evaluator_rejects_non_contract_runtime_aliases(monkeypatch):
    monkeypatch.setattr(evaluator_tools.evaluator_repo, "find_all_with_version", lambda _slug: [])
    result = propose_tool(
        EDITOR,
        "create_evaluator",
        json.dumps({
            "name": "Custom evaluator",
            "skill_md": "# Custom",
            "rubrics": {"input_variables": ["input", "output", "reference"]},
        }),
    )
    assert result["ok"] is False
    assert "'input' → 'prompt'" in result["error"]
    assert "'output' → 'response'" in result["error"]
