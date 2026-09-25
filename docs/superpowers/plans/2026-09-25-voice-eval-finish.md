# Plan — voice-finish (panel wC:p4, Claude)

Những việc còn mở sau đợt 1 Voice Eval. Đọc spec `docs/superpowers/specs/2026-09-25-voice-eval-design.md`
và memory `voice-eval-jarvis` trước. Hai panel Codex đã xong phần của mình. Không sửa `frontend/` và không sửa `~/jarvis`
(nếu thấy lỗi ở đó thì báo panel điều phối wC:p1).

## Task 1 — Chuẩn hoá dạng viết tắt tiếng Anh (TDD)
- Viết test trước trong `backend/tests/test_voice_scoring.py`: `score_transcript("What is the weather", "What's the weather")`
  phải cho WER 0; tương tự `it's/it is`, `don't/do not`, `I'm/I am`, `can't/cannot → can not`, `let's/let us`.
- Cài trong `backend/app/services/voice_eval/scoring.py`: bảng mở rộng viết tắt (không thêm dependency), áp dụng cho CẢ
  reference lẫn hypothesis, sau bước bỏ dấu câu. Không mở rộng `'s` sở hữu mơ hồ (`john's`) — chỉ bảng đã liệt kê
  (`what's, that's, there's, it's, he's, she's, where's, who's, how's, let's` + `n't, 'm, 're, 've, 'll, 'd`).
- Cập nhật mục 4.4 của spec cho khớp.

## Task 2 — Kiểm tra mp3 thật
- Máy không có ffmpeg. Tìm một file `.mp3` có tiếng nói tiếng Anh sẵn trên máy (ví dụ `~/Music`, `~/Downloads`, `~/voicestudio`)
  hoặc cài ffmpeg qua Homebrew nếu có `brew` (hỏi panel điều phối trước khi cài) để chuyển clip `say` sang mp3.
- Chạy `"~/jarvis/ear/.build/Jarvis Ear.app/Contents/MacOS/jarvis-ear" --transcribe-file <file.mp3> --locale en-US --wake jarvis`
  và xác nhận JSON `ok: true`, `duration_ms > 0`.

## Task 3 — E2E lại
- Không đụng server :8000 của người dùng. Chạy `.venv/bin/uvicorn backend.app.main:app --port 8001` từ gốc repo
  (đăng nhập `ui-review@example.com` / `KilnReview2026!`, project `travel`).
- Dùng set "E2E Jarvis say-clips": upload thêm file mp3 ở Task 2, gán nhãn, tạo run mới; xác nhận clip weather với reference
  "What is the weather like in Hanoi tomorrow" giờ có WER 0.
- Chạy `cd backend && PYTHONPATH=.. ../.venv/bin/pytest tests/test_voice_*.py -q`. Tắt server :8001 khi xong.

Commit sau mỗi task (`git add` đúng file, không `git add -A`), message kiểu `fix(voice): …`, kèm dòng
`Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Khi xong trả lời bằng báo cáo ngắn: đã làm gì, lệnh test + kết quả, WER của run mới.
