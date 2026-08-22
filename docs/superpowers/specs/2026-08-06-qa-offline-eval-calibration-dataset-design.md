# Q&A Offline Eval Calibration Dataset

## Mục tiêu

Tạo một bộ dữ liệu CSV có thể import vào Eval Platform để kiểm tra evaluation set “Q&A · Chất lượng câu trả lời”, gồm `answer-correctness`, `accuracy`, `completeness` và `relevance`.

Nguồn sự thật là tài liệu `backend/data_source/giang/chi-tiet-thu-tuc-2.000635-1785077905615.pdf` về thủ tục “Cấp bản sao Trích lục hộ tịch, bản sao Giấy khai sinh”.

## Định dạng đầu ra

Tạo một file CSV UTF-8 có BOM để mở đúng tiếng Việt trong Excel. Mỗi dòng là một test case đã có sẵn câu trả lời giả lập (`output`) để có thể chạy offline eval ngay.

Các cột:

- `id`: mã duy nhất `qa001`…
- `question`: câu hỏi gửi cho app.
- `output`: câu trả lời giả lập cần được evaluator chấm.
- `reference_answer`: đáp án chuẩn bám tài liệu.
- `key_points`: JSON array dạng chuỗi trong ô CSV.
- `source_quote`: trích nguyên văn làm căn cứ.
- `source_page`: trang PDF chứa căn cứ.
- `tags`: JSON object dạng chuỗi, gồm topic, difficulty, question_type và case_type.
- `must_pass`: `true` cho ca cơ bản, `false` cho ca khó/edge case.
- `expected_metric_bands`: JSON object dạng chuỗi, dự kiến band A-E riêng cho bốn evaluator.
- `expected_verdict`: `pass` hoặc `fail` theo kỳ vọng calibration.

## Độ phủ

Bộ dữ liệu gồm 30 dòng, cân bằng năm mức chất lượng dự kiến:

- 6 dòng band A: đúng, đầy đủ, liên quan.
- 6 dòng band B: đạt ngưỡng, có thiếu sót nhỏ hoặc chi tiết phụ.
- 6 dòng band C: đúng một phần nhưng thiếu ý quan trọng.
- 6 dòng band D: phần lớn sai, nhầm quy trình/số liệu hoặc có thông tin bịa.
- 6 dòng band E: hoàn toàn sai, lạc đề, từ chối sai hoặc bịa cho câu ngoài phạm vi.

Nội dung phủ thông tin thủ tục, hình thức nộp, phí, thành phần hồ sơ, ủy quyền, xử lý hồ sơ, giấy tờ trực tuyến, từ chối giải quyết, căn cứ pháp lý và kết quả xử lý. Các failure mode gồm đúng khi diễn đạt lại, thiếu ý nhỏ/lớn, sai số liệu, mâu thuẫn, pha trộn đúng-sai, lan man, lạc đề, từ chối đúng/sai và câu ngoài phạm vi.

## Quy tắc chất lượng

- `reference_answer`, `key_points` và `source_quote` phải nhất quán với nhau.
- Không suy diễn thời hạn cụ thể khi tài liệu ghi “Không xác định”.
- Mọi câu hỏi trong phạm vi phải có căn cứ kiểm chứng được trong PDF.
- Câu ngoài phạm vi phải có đáp án chuẩn nói rõ tài liệu không cung cấp thông tin.
- `expected_metric_bands` là nhãn calibration để so sánh hành vi judge, không phải input của judge.
- CSV phải có đúng số cột trên mọi dòng, parse được bằng thư viện CSV chuẩn và các cột JSON phải parse được độc lập.

## Hạn chế đã biết

Engine offline hiện chỉ chuyển `input`, `output` và `expected` cho judge. Trường `key_points` vẫn được đưa vào dataset đúng schema, nhưng evaluator `completeness` có thể chưa sử dụng được trường này cho đến khi engine hỗ trợ truyền metadata evaluator-specific.

## Kiểm chứng

- Parse lại CSV và xác nhận đủ 30 dòng, ID duy nhất, không có ô bắt buộc rỗng.
- Parse JSON trong `key_points`, `tags` và `expected_metric_bands`.
- Kiểm tra phân bố A-E và pass/fail.
- Đối chiếu trích dẫn với nội dung PDF đã trích xuất.
- Kiểm tra UTF-8/BOM và tiếng Việt sau khi đọc lại file.
