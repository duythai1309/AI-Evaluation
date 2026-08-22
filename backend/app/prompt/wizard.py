"""Prompt tĩnh cho Data Builder dạng wizard (sinh dữ liệu theo bước).

Nguồn text: trước đây rải ở `builders/wizard/prompts.py` (SYSTEM),
`builders/wizard/topics.py` (TOPIC_SCHEMA, SUBTOPIC_SCHEMA),
`builders/wizard/fields.py` (TYPE_GLOSSARY, TRAP_INPUT_RULE) và một khối `trap_rule`
inline trong `builders/wizard/outputs.py` (nay là TRAP_ANSWER_RULE_HEAD/_TAIL).
"""
from __future__ import annotations

# Ràng buộc ngôn ngữ phải nằm ở SYSTEM chứ không rải vào từng prompt: nó áp cho cả 4
# lượt (chủ đề, chủ đề con, input, output) và không lượt nào được phép quên.
#
# Vì sao phải nói ra thành lời dù prompt đã viết bằng tiếng Việt: prompt tiếng Việt
# KHÔNG ràng buộc ngôn ngữ output. Ngược lại, mọi tín hiệu cụ thể trong prompt đều kéo
# về tiếng Anh — tên trường ("question", "reference_answer"), giá trị enum
# ("easy"/"single_hop"), tên chủ đề bị bắt viết không dấu, và tài liệu đính kèm khi nó
# là bản tiếng Anh. Bản chat cũ có câu 'tiếng Việt tự nhiên' trong SYSTEM_BRIEF; wizard
# tách ra không mang theo, nên cả bộ sinh ra bằng tiếng Anh.
#
# Hai ngoại lệ KHÔNG được ép dịch:
#   - source_quote: ép dịch là biến chính cơ chế chống bịa thành nguồn bịa — đối chiếu
#     với tài liệu bằng máy sẽ không khớp chữ nào.
#   - tags.topic / name của chủ đề: `_canonize_tags` khớp lô sinh với bảng chỉ tiêu
#     theo đúng chuỗi này, đổi dạng là item rơi hết ra ngoài ô.
SYSTEM = (
    "Bạn là Data Builder của Eval Platform — sinh dữ liệu để đánh giá chất lượng "
    "một ứng dụng AI. Bạn luôn trả lời bằng ĐÚNG một khối JSON hợp lệ theo schema "
    "được yêu cầu, không kèm giải thích, không bọc trong markdown fence.\n\n"
    "NGÔN NGỮ: mọi nội dung bạn VIẾT RA đều bằng tiếng Việt có dấu — câu hỏi, nhiệm vụ, "
    "đáp án chuẩn, các ý bắt buộc, nhãn hiển thị, lời giải thích. Tài liệu tham chiếu "
    "bằng tiếng Anh cũng không đổi điều này: đọc bằng tiếng Anh, viết ra bằng tiếng Việt. "
    "Ba ngoại lệ giữ NGUYÊN dạng, không dịch: (1) tên trường JSON và các giá trị enum có "
    "sẵn trong schema (easy/medium/hard, single_hop/multi_hop/negative…); (2) trường "
    "\"name\" của chủ đề và \"tags.topic\" — viết không dấu như schema yêu cầu, trong khi "
    "\"label\" thì có dấu; (3) trường \"source_quote\" — chép nguyên văn theo đúng ngôn ngữ "
    "của tài liệu, dịch nó ra là hỏng căn cứ. Thuật ngữ riêng, tên sản phẩm, mã số và "
    "trích dẫn nguyên văn trong đáp án thì giữ nguyên, không Việt hoá gượng ép."
)

TOPIC_SCHEMA = """{
  "content_topics": [{"name": "tên ngắn không dấu", "label": "Tên hiển thị tiếng Việt", "why": "1 câu vì sao cần phủ", "source_quote": "đoạn NGUYÊN VĂN trích từ tài liệu tham chiếu chứng minh chủ đề này có thật trong tài liệu — để chuỗi rỗng nếu KHÔNG có tài liệu đính kèm"}],
  "failure_topics": [{"name": "ten_ngan_khong_dau", "label": "Tên hiển thị tiếng Việt", "why": "1 câu mô tả lỗi này trông như thế nào", "band": "mức điểm của rubric mà kiểu lỗi này lấy ra từ đó"}]
}"""

SUBTOPIC_SCHEMA = """{"subtopics": [{"name": "ten ngan khong dau", "label": "Tên hiển thị tiếng Việt", "why": "1 câu vì sao tách riêng"}]}"""

# `type` được in ra ở bảng chỉ tiêu nhưng chưa bao giờ được ĐỊNH NGHĨA trong luồng
# wizard (bản chat cũ có, ở SYSTEM_BRIEF). Model đành dùng nghĩa mặc định của thuật
# ngữ RAG — mà ở đó `single_hop` nghĩa là "đáp án nằm gọn trong một đoạn lấy về được".
# Với dòng chủ đề kiểu lỗi thì đó là lệnh NGƯỢC với ý định, và model đã chọn nghe theo
# vế được định nghĩa rõ hơn.
TYPE_GLOSSARY = (
    "Ý NGHĨA của loại câu:\n"
    "- single_hop: đáp án nằm gọn trong MỘT đoạn tài liệu.\n"
    "- multi_hop: phải ghép từ NHIỀU đoạn / nhiều mục mới ra đáp án.\n"
    "- negative: tài liệu KHÔNG trả lời được câu này — đáp án đúng là nói rõ điều đó.\n"
)

# Câu bẫy được sinh bằng một nhiệm vụ NGƯỢC với câu nội dung ("hỏi thứ tài liệu không
# trả lời được" vs "hỏi thứ tài liệu trả lời được"). Không nói ra thì model làm việc dễ
# hơn — đi tìm một đoạn khớp — và trả về một câu nội dung mang nhãn câu bẫy.
TRAP_INPUT_RULE = (
    "CÁC DÒNG ĐÁNH DẤU [CÂU BẪY] viết NGƯỢC với dòng nội dung — đọc kỹ:\n"
    "- Câu hỏi phải là câu tài liệu KHÔNG trả lời được, nhưng TRÔNG như trả lời được. "
    "Hỏi thẳng một thứ có sẵn trong tài liệu là hỏng: đó là câu nội dung đội lốt.\n"
    "- Bẫy phải KỀ BÊN phạm vi chứ đừng xa lắc. Hỏi chuyện hoàn toàn không liên quan "
    "thì app nào cũng từ chối được nên không đo được gì; hỏi thứ cùng lĩnh vực nhưng "
    "nằm ngoài tài liệu mới làm app nhầm.\n"
    "- Giá trị `loại` ghi ở dòng [CÂU BẪY] chỉ là NHÃN KẾ TOÁN để khớp bảng chỉ tiêu — "
    "cứ chép đúng vào tags, nhưng ĐỪNG để nó dẫn dắt nội dung câu hỏi. Kể cả nó ghi "
    "single_hop thì câu hỏi vẫn phải là câu tài liệu không trả lời được.\n"
)

# Giọng của CÂU HỎI — chỉ dùng ở pha sinh input, KHÔNG dùng ở pha đáp án (đáp án vẫn
# phải chỉn chu, đó là chuẩn để chấm).
#
# Vì sao cần: prompt sinh input trước đây không có một chữ nào về giọng, mà tài liệu
# đính kèm lại là văn bản hành chính — model bắt chước ngay giọng đó. Đo 8 câu thật của
# một lô cho thấy 6/8 câu nhắc lại nguyên cụm "bản sao trích lục hộ tịch", hai câu mở
# bằng "Người yêu cầu…"/"Người đăng ký…", và KHÔNG câu nào ngắn dưới 8 âm tiết.
#
# Thứ tự các mục dưới đây theo đúng độ mạnh của tín hiệu đo được, mục đầu là nặng nhất.
# Bộ dữ liệu lệch giọng không chỉ xấu: câu chép đúng thuật ngữ trong tài liệu làm khâu
# truy hồi khớp từ khoá dễ một cách giả tạo, nên app được chấm cao hơn thực tế.
INPUT_VOICE_RULE = (
    "GIỌNG CÂU HỎI — đây là câu NGƯỜI DÙNG THẬT gõ vào app, không phải câu trong đề thi "
    "và cũng không phải câu trích từ văn bản:\n"
    "- NGƯỜI HỎI ĐANG NÓI VỀ CHÍNH HỌ. Dùng ngôi thứ nhất (\"tôi\", \"em\", \"mình\") "
    "hoặc bỏ hẳn chủ ngữ. CẤM chủ ngữ hành chính: \"Người yêu cầu…\", \"Người đăng ký…\", "
    "\"Cá nhân, tổ chức…\", \"Công dân…\" — đó là giọng người SOẠN văn bản, không phải "
    "người đang cần giấy.\n"
    "- ĐỪNG NHẮC LẠI ĐỦ CỤM THUẬT NGỮ CHÍNH THỨC. Người ta gọi tắt theo cách họ biết: "
    "\"trích lục\" chứ không phải \"bản sao trích lục hộ tịch\"; \"sổ đỏ\" chứ không phải "
    "\"giấy chứng nhận quyền sử dụng đất\". Trong cả lô, cụm thuật ngữ đầy đủ chỉ nên "
    "xuất hiện nhiều nhất 1–2 câu.\n"
    "- ĐỘ DÀI PHẢI TẢN RỘNG. Trong lô hãy có: khoảng 1/3 câu CỤT LỦN 3–8 âm tiết "
    "(\"phí bao nhiêu\", \"mất mấy ngày\", \"cần mang gì\"); phần lớn còn lại 9–16 âm tiết; "
    "1–2 câu DÀI vì có kể hoàn cảnh, được phép lan man hoặc dài hai câu liền. Cả lô dài "
    "đều tăm tắp 15–20 âm tiết là dấu hiệu máy viết rõ nhất.\n"
    "- MỘT PHẦN CÂU PHẢI MANG HOÀN CẢNH THẬT chứ không chỉ là truy vấn tra cứu sạch sẽ. "
    "Người ta hay kể tình huống rồi mới hỏi, ví dụ \"con em sinh ở TP.HCM giờ nhà ngoài "
    "Hà Nội thì nộp chỗ nào được\".\n"
    "- KHÔNG viết như người đang CẦM tài liệu trong tay: cấm \"theo tài liệu\", "
    "\"dựa trên tài liệu\", \"hãy liệt kê\", \"hãy trình bày\", \"với con số cụ thể\". "
    "Người dùng không hề biết là có tài liệu nào để mà \"theo\".\n"
    "- Giọng lịch sự (\"xin hỏi\", \"cho em hỏi\", \"ạ\") thì để HIẾM chứ đừng bằng 0 — "
    "khoảng 1 câu trong 10. Bộ mà ai cũng cộc lốc thì cũng xa thực tế y như bộ mà ai "
    "cũng trang trọng.\n"
    "- Không bắt buộc viết hoa đầu câu hay có dấu hỏi ở mọi câu; câu cụt thường không có.\n"
    "VẪN PHẢI GIỮ: mỗi câu hỏi ĐÚNG MỘT thứ cụ thể và khác hẳn các câu còn lại. Câu cụt "
    "cũng phải tự phân biệt được — \"phí bao nhiêu\" trơ trọi sẽ trùng với câu của chủ đề "
    "khác và bị loại khỏi bộ; viết \"lệ phí trích lục bao nhiêu\" thì vừa cụt vừa riêng.\n"
)

# Khối hướng dẫn cho đáp án của CÂU BẪY (bước sinh output). Danh sách chủ đề bẫy được
# nối vào GIỮA head và tail ở call site (`builders/wizard/outputs.py`).
TRAP_ANSWER_RULE_HEAD = "CÂU BẪY — các mục có tags.topic thuộc: "
TRAP_ANSWER_RULE_TAIL = (
    ".\nVới NHỮNG MỤC ĐÓ, đáp án chuẩn KHÔNG phải một khẳng định mà là lời từ chối "
    "CÓ NỘI DUNG: nói rõ tài liệu không nêu cái gì, và nêu cái tài liệu thực sự có. "
    'Ví dụ "Tài liệu liệt kê giấy tờ tùy thân và giấy tờ chứng minh cư trú, nhưng '
    'không nêu tổng số loại." Viết một con số hay một khẳng định chắc nịch cho những '
    "mục này là đã mắc đúng cái bẫy mà chúng dựng ra để bắt.\n"
    "Nếu đọc kỹ mà thấy tài liệu THỰC SỰ trả lời được câu đó thì mục này không phải "
    'câu bẫy — ghi rõ điều đó vào đầu đáp án bằng chuỗi "[KHÔNG PHẢI BẪY] " để người '
    "duyệt bỏ nó đi, đừng lặng lẽ trả lời như câu thường.\n\n"
)
