// Operation của evaluator heuristic (kind=heuristic) — luật kiểm cố định, chọn 1 khi
// cấu hình, KHÁC hẳn criteria của judge/classifier (đó là mô tả cho AI phán đoán, còn
// đây là hàm code chấm dứt khoát đúng/sai). Nhóm similarity cần thêm threshold.
// Dùng chung giữa trang Evaluator (sửa config gốc) và drawer New run/Online session
// (ghi đè riêng cho 1 lần chạy) — xem backend/metrics/heuristic/heuristic.config.json
// và backend/app/services/judging/heuristic.py.
export const HEURISTIC_OPERATIONS = [
  { value: 'equals', label: 'equals — khớp chính xác đáp án', ref: 'Đáp án chuẩn (câu trả lời phải khớp y hệt)' },
  { value: 'contains', label: 'contains — chứa chuỗi (phân biệt hoa/thường)', ref: 'Chuỗi cần xuất hiện trong câu trả lời' },
  { value: 'icontains', label: 'icontains — chứa chuỗi (không phân biệt hoa/thường)', ref: 'Chuỗi cần xuất hiện trong câu trả lời' },
  { value: 'starts_with', label: 'starts_with — bắt đầu bằng', ref: 'Đoạn câu trả lời phải bắt đầu bằng' },
  { value: 'regex', label: 'regex — khớp mẫu regex', ref: 'Mẫu regex cần khớp' },
  { value: 'is_json', label: 'is_json — là JSON hợp lệ', ref: 'JSON schema (để trống nếu chỉ cần đúng là JSON hợp lệ)' },
  { value: 'length', label: 'length — độ dài trong khoảng', ref: 'Độ dài tối thiểu,tối đa — vd: 10,200' },
  { value: 'levenshtein', label: 'levenshtein — độ giống theo khoảng cách sửa', ref: 'Đáp án mẫu để so sánh độ giống', similarity: true },
  { value: 'bleu', label: 'bleu — độ giống bản dịch', ref: 'Đáp án mẫu để so sánh độ giống', similarity: true },
  { value: 'rouge', label: 'rouge — độ giống bản tóm tắt', ref: 'Đáp án mẫu để so sánh độ giống', similarity: true },
  { value: 'blocklist', label: 'blocklist — không được chứa từ cấm', ref: 'Danh sách từ/cụm cấm, mỗi dòng 1 mục' },
  { value: 'language_detect', label: 'language_detect — đúng ngôn ngữ', ref: 'Mã ngôn ngữ mong muốn — vd: vi, en' },
  { value: 'custom_code', label: 'custom_code — hàm tuỳ biến (chưa hỗ trợ chạy thật)', ref: 'Không cần — logic nằm trong code tuỳ biến' },
];
