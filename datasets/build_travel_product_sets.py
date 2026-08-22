"""Sinh bộ dataset Offline Eval cho trợ lý du lịch, DỰNG TỪ LOG THẬT trong travel-data/.

Không bịa câu hỏi: mọi câu hỏi đều là lượt người dùng có thật trong
agent_trip_chat_messages, còn dữ kiện đối chiếu lấy thẳng từ knowledge graph của
chính sản phẩm. Ba bộ, mỗi bộ đánh một lỗi mà log đã bộc lộ:

  1. travel-routing.csv   — router chọn sai nhánh ("thế còn Nha Trang" lúc đi
                            information_finder, lúc đi explorer). Chấm bằng CODE
                            (routing-accuracy, trajectory_match) nên không tốn
                            tiền LLM và không có chuyện judge đoán.
  2. travel-memory.csv    — mất ngữ cảnh giữa các lượt: user nói "lên plan đi
                            những chỗ đó" ngay sau khi agent vừa liệt kê, agent
                            hỏi lại "Bạn muốn đi tỉnh hoặc thành phố nào?" và
                            lặp y hệt một câu làm rõ 3 lượt liền.
  3. travel-kg-grounding.csv — bịa dữ kiện. Câu hỏi về địa điểm CÓ THẬT trong
                            knowledge graph, đáp án chuẩn lấy từ chính KG nên
                            kiểm chứng được, không phụ thuộc ý kiến.

Chạy: .venv/bin/python datasets/build_travel_product_sets.py
"""
from __future__ import annotations

import csv
import json
import random
from collections import defaultdict
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "travel-data"
OUT = Path(__file__).resolve().parent

csv.field_size_limit(10**9)


def read(name: str) -> list[dict]:
    with (SRC / name).open(encoding="utf-8", errors="replace") as handle:
        return list(csv.DictReader(handle))


def write(name: str, columns: list[str], rows: list[dict]) -> None:
    # BOM để Excel mở đúng tiếng Việt, cùng quy ước với các bộ dataset đang có.
    with (OUT / name).open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)
    print(f"{name}: {len(rows)} dòng")


# ── Nhánh router mà mỗi kiểu câu hỏi PHẢI đi vào ────────────────────────────
# Nhãn do người gán, không lấy từ `route` quan sát được — nếu lấy route quan sát
# thì mọi dòng đều đúng 100% và bộ này không đo được gì.
ROUTES = {
    "information_finder": "Hỏi thông tin về điểm đến, chưa yêu cầu xếp lịch",
    "explorer": "Yêu cầu lập/sửa lịch trình theo số ngày, địa điểm",
    "finish": "Kết thúc lượt, không cần gọi nhánh nghiệp vụ nào",
}

EXPECTED_ROUTE = {
    "hà nội có những chỗ nào hay?": "information_finder",
    "lên lịch đi hết những nơi vừa kể trong 2 ngày": "explorer",
    "lập kế hoạch đà nẵng 2 ngày, tham quan cầu rồng": "explorer",
    "lên kế hoạch du lịch hà nội 2 ngày.": "explorer",
    "tôi muốn biết thêm về hà nội.": "information_finder",
    "vũng tàu thì soa.": "information_finder",
    "thế còn nha trang": "information_finder",
    "lập kế hoạch hà nội 2 ngày, tham quan hồ hoàn kiếm và văn miếu": "explorer",
    "hà nội có j chơi": "information_finder",
    "lên plan đi những chỗ đó cho tôi trong 2 ngày": "explorer",
    "đi hết": "explorer",
    "tôi muốn đi hết các địa điểm đc gợi ý bên trên'": "explorer",
}


def conversations() -> list[list[dict]]:
    """Gom message thành từng hội thoại, sắp theo `sequence`."""
    by_chat = defaultdict(list)
    for m in read("agent_trip_chat_messages.csv"):
        by_chat[m["chat_id"]].append(m)
    out = []
    for msgs in by_chat.values():
        msgs.sort(key=lambda m: int(m["sequence"]))
        out.append(msgs)
    return out


def build_routing() -> None:
    """Mỗi lượt user + nhánh agent ĐÃ chọn, đối chiếu nhánh ĐÚNG PHẢI chọn."""
    rows = []
    for chat in conversations():
        for i, msg in enumerate(chat):
            if msg["role"] != "user":
                continue
            reply = chat[i + 1] if i + 1 < len(chat) else None
            if not reply or reply["role"] != "assistant" or not reply["route"]:
                continue
            question = msg["content"].strip()
            expected = EXPECTED_ROUTE.get(question.lower())
            if not expected:
                continue
            observed = reply["route"]
            # `output` = trajectory theo hình dạng agentevals mà TrajectoryJudge đọc:
            # mảng message, tool_calls[].function.name là nhánh router đã chọn.
            trajectory = [
                {"role": "user", "content": question},
                {"role": "assistant", "content": "",
                 "tool_calls": [{"function": {"name": observed, "arguments": "{}"}}]},
            ]
            rows.append({
                "id": f"rt-{msg['id'][:8]}",
                "question": question,
                "output": json.dumps(trajectory, ensure_ascii=False),
                "expected_tools": json.dumps([{"name": expected, "args": {}}], ensure_ascii=False),
                "observed_route": observed,
                "expected_route": expected,
                "context": ROUTES[expected],
                "tags": json.dumps({
                    "turn_index": i,
                    "is_followup": i > 0,
                    "case_type": "correct_route" if observed == expected else "wrong_route",
                }, ensure_ascii=False),
            })
    write("travel-routing.csv",
          ["id", "question", "output", "expected_tools", "observed_route",
           "expected_route", "context", "tags"], rows)
    wrong = sum(1 for r in rows if json.loads(r["tags"])["case_type"] == "wrong_route")
    print(f"   → {wrong}/{len(rows)} lượt router chọn SAI nhánh trong log thật")


def build_memory() -> None:
    """Lượt phụ thuộc ngữ cảnh: câu hỏi chỉ hiểu được nhờ các lượt TRƯỚC đó."""
    # Câu tự đứng một mình đã đủ nghĩa thì không đo được trí nhớ — chỉ lấy lượt
    # có đại từ/tham chiếu ngược ("những chỗ đó", "thế còn", "đi hết", "bên trên").
    REFERRING = ("chỗ đó", "những nơi vừa kể", "thế còn", "đi hết", "bên trên", "vừa kể")
    rows = []
    for chat in conversations():
        for i, msg in enumerate(chat):
            if msg["role"] != "user":
                continue
            text = msg["content"].strip()
            if not any(k in text.lower() for k in REFERRING) or i == 0:
                continue
            reply = chat[i + 1] if i + 1 < len(chat) else None
            if not reply or reply["role"] != "assistant":
                continue
            history = [{"role": m["role"], "content": m["content"]} for m in chat[:i]]
            answer = (reply["clarification_question"] or reply["content"] or "").strip()
            # Agent hỏi lại đúng thứ đã có trong lịch sử = mất ngữ cảnh.
            asked_again = bool(reply["clarification_question"])
            rows.append({
                "id": f"mem-{msg['id'][:8]}",
                "question": text,
                "conversation": json.dumps(history, ensure_ascii=False),
                "output": answer,
                "context": "Câu hỏi tham chiếu ngược tới nội dung agent vừa nêu ở các lượt trước.",
                "tags": json.dumps({
                    "turn_index": i,
                    "route": reply["route"],
                    "case_type": "asked_again" if asked_again else "answered",
                }, ensure_ascii=False),
            })
    write("travel-memory.csv",
          ["id", "question", "conversation", "output", "context", "tags"], rows)
    again = sum(1 for r in rows if json.loads(r["tags"])["case_type"] == "asked_again")
    print(f"   → {again}/{len(rows)} lượt agent hỏi lại thứ đã có trong hội thoại")


def build_kg_grounding(limit_per_kind: int = 20, seed: int = 7) -> None:
    """Câu hỏi về địa điểm CÓ THẬT, đáp án lấy thẳng từ knowledge graph.

    `output` để TRỐNG có chủ ý: bộ này đo chính sản phẩm, nên output phải do app
    sinh ra (chạy qua Connector) chứ không phải do người viết dataset đặt vào.
    """
    props = defaultdict(dict)
    for p in read("knowledge_properties.csv"):
        if p["key"] in ("address", "rating", "review_count", "price_min", "price_max", "description"):
            props[p["entity_id"]][p["key"]] = p["value"]

    entities = [e for e in read("knowledge_entities.csv") if props.get(e["id"], {}).get("address")]
    by_type = defaultdict(list)
    for e in entities:
        by_type[e["entity_type"]].append(e)

    rng = random.Random(seed)
    rows = []
    # Chỉ hỏi những gì KG thật sự có và ổn định theo thời gian. `rating` bị loại:
    # nó đổi liên tục nên nhãn hôm nay sai vào tháng sau, judge chấm sai mà không
    # phải lỗi sản phẩm.
    TEMPLATES = [
        ("address", "{name} nằm ở địa chỉ nào?",
         lambda p: p.get("address"),
         lambda name, v: f"{name} có địa chỉ: {v}."),
        ("price", "Đi {name} thì tầm giá khoảng bao nhiêu?",
         lambda p: (f'{p["price_min"]}–{p["price_max"]}'
                    if p.get("price_min") and p.get("price_max") else None),
         lambda name, v: f"Mức giá tham khảo của {name} khoảng {v} VND. "
                         f"Giá có thể thay đổi theo thời điểm nên cần kiểm tra lại trước khi đi."),
    ]

    for entity_type in ("Restaurant", "TravelPlace", "Accommodation", "DrinkDessert"):
        pool = by_type.get(entity_type, [])
        rng.shuffle(pool)
        taken = 0
        for e in pool:
            if taken >= limit_per_kind:
                break
            p = props[e["id"]]
            name = e["canonical_name"].strip()
            if not name or len(name) < 3:
                continue
            for key, q_tpl, get, ref_tpl in TEMPLATES:
                value = get(p)
                if not value:
                    continue
                rows.append({
                    "id": f"kg-{key}-{e['id'][-8:]}",
                    "question": q_tpl.format(name=name),
                    "output": "",  # app sinh ra qua Connector
                    "reference_answer": ref_tpl(name, value),
                    "key_points": json.dumps([name, str(value)], ensure_ascii=False),
                    "context": f"{entity_type} có trong knowledge graph của sản phẩm. "
                               f"Trạng thái dữ liệu: {e['status']}.",
                    "tags": json.dumps({
                        "entity_type": entity_type, "fact": key,
                        "entity_status": e["status"], "language": "vi",
                    }, ensure_ascii=False),
                })
                taken += 1
                break
    write("travel-kg-grounding.csv",
          ["id", "question", "output", "reference_answer", "key_points", "context", "tags"], rows)


if __name__ == "__main__":
    build_routing()
    build_memory()
    build_kg_grounding()
