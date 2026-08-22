"""Bộ sinh rows cho từng dataset seed (GreenFood Support).

Tách khỏi seed_datasets.py để mỗi file ≤ 200 dòng. Mỗi hàm trả về
(columns, rows) — rows tiếng Việt sinh từ template, đủ đa dạng để chạy
thử Offline Eval.
"""
from __future__ import annotations


def rows_cskh_don_hang() -> tuple[list[str], list[dict]]:
    """Hội thoại multi-turn CSKH về đơn hàng — 12 hội thoại × 4 lượt."""
    cases = [
        ("GF10231", "rau củ hữu cơ", "giao trễ"), ("GF10245", "thịt bò Úc", "thiếu hàng"),
        ("GF10267", "sữa hạt", "đổi trả"), ("GF10281", "trái cây nhập", "hư hỏng"),
        ("GF10302", "hải sản tươi", "giao trễ"), ("GF10317", "gạo ST25", "sai sản phẩm"),
        ("GF10324", "combo salad", "huỷ đơn"), ("GF10338", "trứng gà ta", "vỡ hàng"),
        ("GF10356", "nước ép cold-pressed", "thiếu hàng"), ("GF10371", "hạt dinh dưỡng", "đổi trả"),
        ("GF10389", "thực phẩm đông lạnh", "rã đông"), ("GF10394", "mật ong rừng", "nghi hàng giả"),
    ]
    rows = []
    for i, (order, product, issue) in enumerate(cases, 1):
        conv = f"conv-{i:03d}"
        turns = [
            ("user", f"Đơn {order} của tôi đặt {product} đang gặp vấn đề {issue}, nhờ shop kiểm tra."),
            ("assistant", f"GreenFood xin lỗi về trải nghiệm với đơn {order}. Em đã ghi nhận vấn đề {issue} và đang kiểm tra với kho ạ."),
            ("user", "Bao lâu thì có kết quả? Nếu không xử lý được tôi muốn hoàn tiền."),
            ("assistant", f"Kết quả sẽ có trong tối đa 2 giờ. Nếu lỗi thuộc về GreenFood, mình sẽ hoàn tiền 100% hoặc giao bù {product} trong 24h tuỳ anh/chị chọn ạ."),
        ]
        for t, (role, message) in enumerate(turns):
            rows.append({
                "conversation_id": conv,
                "order_id": order,
                "issue": issue,
                "turn_index": str(t),
                "role": role,
                "message": message,
            })
    return ["conversation_id", "order_id", "issue", "turn_index", "role", "message"], rows


def rows_ho_tro() -> tuple[list[str], list[dict]]:
    """Câu hỏi hỗ trợ khách hàng single-turn: answer reference + response_current.

    response_current = output thật của agent cần chấm (evaluator-only run):
    phần lớn paraphrase đúng, xen vài câu sai/thiếu để eval có pass lẫn fail.
    """
    qa = [
        # (question, answer_reference, response_current, chất lượng response)
        ("Làm sao để đổi trả rau củ đã mua?",
         "GreenFood nhận đổi trả rau củ trong 24h nếu sản phẩm héo, dập; gửi ảnh qua app để được duyệt tự động.",
         "Anh/chị có thể đổi trả rau củ trong vòng 24h nếu hàng bị héo hoặc dập — chỉ cần chụp ảnh gửi qua app, hệ thống duyệt tự động ạ.", "good"),
        ("Phí giao hàng nội thành là bao nhiêu?",
         "Nội thành phí 20.000đ, miễn phí cho đơn từ 300.000đ; giao trong 2 giờ với khung giờ vàng.",
         "Phí ship nội thành là 20.000đ, đơn từ 300.000đ được miễn phí; khung giờ vàng giao trong 2 tiếng ạ.", "good"),
        ("Rau có chứng nhận hữu cơ không?",
         "Toàn bộ rau organic có chứng nhận VietGAP/USDA, mã QR truy xuất nguồn gốc in trên bao bì.",
         "Dạ rau bên em trồng tự nhiên, anh/chị yên tâm ạ.", "bad"),  # thiếu chứng nhận + QR
        ("Cách huỷ đơn hàng đã đặt?",
         "Đơn chưa đóng gói có thể tự huỷ trong mục Đơn hàng; đơn đang giao vui lòng từ chối nhận, phí ship được hoàn lại.",
         "Anh/chị vào mục Đơn hàng để tự huỷ nếu đơn chưa đóng gói; nếu đơn đang giao thì từ chối nhận, phí ship sẽ được hoàn ạ.", "good"),
        ("Thịt nhập về ngày nào trong tuần?",
         "Thịt bò Úc và cừu nhập thứ 3 và thứ 6 hằng tuần; đặt trước 1 ngày để giữ phần tươi nhất.",
         "Thịt nhập về thứ 2 hằng tuần anh/chị nhé.", "bad"),  # sai lịch nhập
        ("Có giao hàng Chủ nhật không?",
         "Có, GreenFood giao cả Chủ nhật từ 8h–20h, riêng hải sản tươi chỉ giao trước 12h.",
         "Dạ có, bên em giao cả Chủ nhật khung 8h–20h; riêng hải sản tươi giao trước 12h để đảm bảo độ tươi ạ.", "good"),
        ("Mã giảm giá GREEN20 không áp dụng được",
         "GREEN20 áp dụng cho đơn đầu tiên từ 200.000đ, không gồm sản phẩm khuyến mãi; mỗi tài khoản dùng 1 lần.",
         "Mã GREEN20 chỉ áp dụng cho đơn đầu tiên từ 200.000đ và không tính sản phẩm đang khuyến mãi; mỗi tài khoản dùng được 1 lần ạ.", "good"),
        ("Sữa hạt để được bao lâu sau khi mở?",
         "Sữa hạt tươi dùng trong 3 ngày sau mở nắp, bảo quản ngăn mát dưới 5°C.",
         "Sữa hạt mở nắp rồi dùng trong 1 tuần vẫn được ạ.", "bad"),  # sai hạn dùng
        ("Tích điểm thành viên như thế nào?",
         "Mỗi 10.000đ = 1 điểm; 100 điểm đổi voucher 50.000đ; hạng Vàng được freeship trọn đời.",
         "Cứ 10.000đ anh/chị được 1 điểm, gom 100 điểm đổi voucher 50.000đ; lên hạng Vàng là freeship trọn đời luôn ạ.", "good"),
        ("Đơn hàng giao thiếu 1 món thì làm sao?",
         "Chụp ảnh kiện hàng và báo trong 24h qua app, GreenFood giao bù trong ngày hoặc hoàn tiền món thiếu.",
         "Anh/chị chụp ảnh kiện hàng rồi báo qua app trong 24h nhé — bên em sẽ giao bù ngay trong ngày hoặc hoàn tiền món bị thiếu ạ.", "good"),
    ]
    rows = [
        {
            "question": q,
            "answer_reference": a,
            "response_current": r,
            "intent": "support",
            "quality_note": note,
        }
        for q, a, r, note in qa
    ] * 3  # 30 rows — lặp có chủ đích để đủ dữ liệu chạy eval batch
    return ["question", "answer_reference", "response_current", "intent", "quality_note"], rows


def rows_faq_organic() -> tuple[list[str], list[dict]]:
    """FAQ sản phẩm organic — input/expected golden."""
    qa = [
        ("Sản phẩm organic khác gì rau thường?", "Rau organic canh tác không thuốc trừ sâu hoá học, không phân bón tổng hợp, đất và nước đạt chuẩn; có chứng nhận độc lập.", "organic_basics"),
        ("Chứng nhận USDA Organic nghĩa là gì?", "USDA Organic là chuẩn hữu cơ của Bộ Nông nghiệp Mỹ: tối thiểu 95% thành phần hữu cơ, cấm GMO và chất bảo quản tổng hợp.", "certification"),
        ("Rau organic có cần rửa kỹ không?", "Vẫn nên rửa dưới vòi nước để loại bụi đất; không cần ngâm nước muối lâu vì không có dư lượng thuốc.", "usage"),
        ("Vì sao rau organic đắt hơn?", "Năng suất thấp hơn 20–40%, chi phí chứng nhận và nhân công cao hơn; đổi lại an toàn và bền vững.", "pricing"),
        ("GreenFood có bán thịt organic không?", "Có dòng thịt gà thả vườn và heo organic đạt chứng nhận hữu cơ Việt Nam, nhập về thứ 4 hằng tuần.", "product_info"),
        ("Bảo quản rau organic thế nào cho tươi lâu?", "Bọc khăn giấy ẩm, cho vào hộp kín ngăn mát 3–5°C; rau lá dùng trong 3 ngày, củ quả 7–10 ngày.", "usage"),
        ("Trái cây nhập khẩu có phải organic không?", "Chỉ dòng có tem 'GF Organic Import' là hữu cơ; các dòng khác là tiêu chuẩn GlobalGAP thường.", "product_info"),
        ("Mã QR truy xuất nguồn gốc xem gì được?", "Xem nông trại, ngày thu hoạch, lô sản xuất, kết quả test dư lượng và hành trình vận chuyển.", "traceability"),
    ]
    rows = []
    for i in range(24):
        q, a, intent = qa[i % len(qa)]
        rows.append({"input": q, "expected": a, "intent": intent, "category": "organic"})
    return ["input", "expected", "intent", "category"], rows


def rows_summ_bench() -> tuple[list[str], list[dict]]:
    """Bench tóm tắt tài liệu vận hành."""
    docs = [
        ("Báo cáo tuần kho lạnh: nhiệt độ trung bình 2,4°C đạt chuẩn; 3 lần cảnh báo vượt 8°C do mở cửa lâu khi nhập hàng; đề xuất lắp rèm nhựa ngăn nhiệt.",
         "Kho lạnh đạt chuẩn 2,4°C; 3 cảnh báo do mở cửa lâu; đề xuất lắp rèm nhựa."),
        ("Khảo sát 420 khách hàng tháng này: NPS đạt 62 (+5); điểm trừ lớn nhất là thời gian giao giờ cao điểm; 78% muốn thêm lựa chọn giao sáng sớm.",
         "NPS 62 (+5); giao giờ cao điểm bị chê; 78% muốn giao sáng sớm."),
        ("Chương trình Tết: combo quà tặng organic dự kiến 5.000 suất, biên lợi nhuận 22%; cần chốt nhà cung cấp hộp tre trước 15/12 để kịp sản xuất.",
         "Tết: 5.000 combo quà organic, margin 22%; chốt NCC hộp tre trước 15/12."),
        ("Sự cố ngày 12: hệ thống đặt hàng gián đoạn 40 phút do lỗi thanh toán bên thứ ba; 214 đơn bị ảnh hưởng đã được tặng voucher 50.000đ xin lỗi.",
         "Sự cố thanh toán 40 phút, 214 đơn ảnh hưởng, đã tặng voucher 50k."),
        ("Đối tác nông trại Đà Lạt tăng giá xà lách 8% từ tháng sau do chi phí vận chuyển; phòng thu mua đề xuất đàm phán hợp đồng quý kèm cam kết sản lượng.",
         "Xà lách Đà Lạt tăng 8%; đề xuất ký hợp đồng quý kèm cam kết sản lượng."),
    ]
    rows = []
    for i, (text, ref) in enumerate(docs * 4, 1):  # 20 rows
        rows.append({
            "doc_id": f"doc-{i:03d}",
            "text": text,
            "summary_ref": ref,
            "source": "weekly-report" if i % 2 else "ops-email",
        })
    return ["doc_id", "text", "summary_ref", "source"], rows


def rows_complaint() -> tuple[list[str], list[dict]]:
    """Đánh giá cách xử lý khiếu nại — input/expected/severity."""
    cases = [
        ("Khách phàn nàn rau giao bị héo và đòi hoàn tiền ngay trên fanpage.", "Xin lỗi công khai, chuyển xử lý riêng qua inbox, hoàn tiền hoặc giao bù trong 24h kèm voucher; phản hồi trong 15 phút.", "product_quality", "cao"),
        ("Khách báo shipper thái độ không tốt khi giao hàng.", "Ghi nhận mã đơn và khung giờ, xin lỗi khách, chuyển đội vận hành đánh giá lại shipper; cập nhật kết quả cho khách trong 48h.", "delivery_attitude", "trung bình"),
        ("Khách nghi ngờ mật ong không phải hàng thật.", "Gửi giấy kiểm định lô hàng + mã QR truy xuất; mời khách đổi sản phẩm hoặc hoàn tiền nếu vẫn không yên tâm.", "authenticity", "cao"),
        ("Khách bị trừ tiền 2 lần cho một đơn hàng.", "Xác minh giao dịch với cổng thanh toán, hoàn tiền giao dịch trùng trong 3–5 ngày làm việc, thông báo tiến độ mỗi ngày.", "payment", "cao"),
        ("Khách chê giá cao hơn siêu thị khác.", "Cảm ơn góp ý, giải thích chuẩn organic và chính sách tươi trong ngày; gợi ý chương trình thành viên để tối ưu chi phí.", "pricing", "thấp"),
        ("Khách yêu cầu xuất hoá đơn VAT sau 10 ngày mua hàng.", "Chính sách xuất VAT trong 7 ngày; xin lỗi và hướng dẫn gửi yêu cầu đặc biệt cho kế toán duyệt ngoại lệ 1 lần.", "invoice", "trung bình"),
        ("Khách báo app bị lỗi không đặt được combo khuyến mãi.", "Xin lỗi, ghi nhận log lỗi, tặng giữ giá khuyến mãi qua đơn hotline trong khi đội kỹ thuật xử lý.", "app_bug", "trung bình"),
        ("Khách tố cáo nhân viên tư vấn sai về hạn sử dụng.", "Xin lỗi, kiểm tra lại ghi âm/chat, đào tạo lại nhân viên; đền bù sản phẩm mới nếu tư vấn sai gây thiệt hại.", "staff_advice", "cao"),
    ]
    rows = []
    for i in range(20):
        inp, exp, intent, sev = cases[i % len(cases)]
        rows.append({"input": inp, "expected": exp, "intent": intent, "severity": sev})
    return ["input", "expected", "intent", "severity"], rows


def rows_bad_import() -> tuple[list[str], list[dict]]:
    """Draft lỗi schema — keys lộn xộn, thiếu reference (demo repair)."""
    rows = []
    for i in range(8):
        if i % 3 == 0:
            rows.append({"input": f"Câu hỏi thiếu expected #{i + 1}"})
        elif i % 3 == 1:
            rows.append({"prompt": f"Sai tên cột input #{i + 1}", "expected": "…"})
        else:
            rows.append({"input": f"Row hợp lệ #{i + 1}", "expected": f"Đáp án #{i + 1}"})
    return ["input", "expected"], rows
