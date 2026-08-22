import json

from backend.app.builders.wizard import topics as topics_module
from backend.app.builders.wizard.topics import _unverified_content_topics


def test_unverified_content_topics_flags_quote_not_in_docs():
    """Model được dặn 'bám sát tài liệu' nhưng vẫn có thể bịa — ca thật: chủ đề tổng
    "hành chính công" + tài liệu về đăng ký đất đai, model tự đẻ ra nhóm chủ đề "đăng
    nhập" không hề có trong tài liệu lẫn chủ đề tổng."""
    topics = [
        {
            "name": "trang-thai-dang-nhap",
            "label": "Trạng thái đăng nhập",
            "source_quote": "Tài liệu nêu rõ trạng thái hiện tại là \"Chưa đăng nhập\"",
        }
    ]
    docs = [{"name": "thu-tuc.pdf", "content": "Đăng ký biện pháp bảo đảm bằng quyền sử dụng đất."}]
    assert _unverified_content_topics(topics, docs) == ["Trạng thái đăng nhập"]


def test_unverified_content_topics_accepts_quote_found_in_docs():
    topics = [
        {
            "name": "doi-tuong-thuc-hien",
            "label": "Đối tượng thực hiện",
            "source_quote": "Doanh nghiệp Việt Nam, Doanh nghiệp có vốn đầu tư nước ngoài",
        }
    ]
    docs = [{
        "name": "thu-tuc.pdf",
        "content": "Đối tượng thực hiện Doanh nghiệp Việt Nam, Doanh nghiệp có vốn đầu tư nước ngoài, Công dân Việt Nam.",
    }]
    assert _unverified_content_topics(topics, docs) == []


def test_unverified_content_topics_flags_missing_quote():
    topics = [{"name": "x", "label": "X", "source_quote": ""}]
    docs = [{"name": "d.md", "content": "Nội dung bất kỳ."}]
    assert _unverified_content_topics(topics, docs) == ["X"]


def test_unverified_content_topics_noop_without_docs():
    topics = [{"name": "x", "label": "X", "source_quote": ""}]
    assert _unverified_content_topics(topics, []) == []


def _target():
    return {
        "code": "accuracy",
        "name": "accuracy",
        "kind": "judge",
        "item_fields": [{"field": "question", "type": "string", "required": True}],
        "criteria": {},
    }


def test_suggest_topics_warns_when_content_topics_lack_real_grounding(monkeypatch):
    monkeypatch.setattr(topics_module, "_model_or_422", lambda *_a: object())
    monkeypatch.setattr(topics_module.eval_target, "find_many", lambda *_a: [_target()])
    monkeypatch.setattr(topics_module.eval_target, "merge", lambda targets: targets[0] if targets else None)
    monkeypatch.setattr(topics_module, "target_brief", lambda _t: "")

    def fake_llm(_config, _system, _prompt):
        return json.dumps({
            "content_topics": [
                {
                    "name": "dang-nhap",
                    "label": "Trạng thái đăng nhập",
                    "why": "App cần biết trạng thái đăng nhập",
                    "source_quote": "câu này không hề có trong tài liệu",
                }
            ],
            "failure_topics": [],
        })

    monkeypatch.setattr(topics_module, "llm_once", fake_llm)

    result = topics_module.suggest_topics(
        slug="demo",
        evaluators=["accuracy"],
        payload={
            "root_topic": "Hành chính công",
            "docs": [{"name": "thu-tuc.pdf", "content": "Đăng ký biện pháp bảo đảm bằng quyền sử dụng đất."}],
        },
    )

    assert len(result["content_topics"]) == 1
    assert any("không có trích dẫn khớp tài liệu" in w for w in result["warnings"])
    assert any("Trạng thái đăng nhập" in w for w in result["warnings"])


def test_suggest_topics_no_warning_when_quote_matches_docs(monkeypatch):
    monkeypatch.setattr(topics_module, "_model_or_422", lambda *_a: object())
    monkeypatch.setattr(topics_module.eval_target, "find_many", lambda *_a: [_target()])
    monkeypatch.setattr(topics_module.eval_target, "merge", lambda targets: targets[0] if targets else None)
    monkeypatch.setattr(topics_module, "target_brief", lambda _t: "")

    def fake_llm(_config, _system, _prompt):
        return json.dumps({
            "content_topics": [
                {
                    "name": "doi-tuong",
                    "label": "Đối tượng thực hiện",
                    "why": "Cần phủ nhóm đối tượng áp dụng",
                    "source_quote": "Đăng ký biện pháp bảo đảm bằng quyền sử dụng đất",
                }
            ],
            "failure_topics": [],
        })

    monkeypatch.setattr(topics_module, "llm_once", fake_llm)

    result = topics_module.suggest_topics(
        slug="demo",
        evaluators=["accuracy"],
        payload={
            "root_topic": "Hành chính công",
            "docs": [{"name": "thu-tuc.pdf", "content": "Đăng ký biện pháp bảo đảm bằng quyền sử dụng đất."}],
        },
    )

    assert not any("không có trích dẫn khớp tài liệu" in w for w in result["warnings"])
