# Plan — voice-core (panel wC:p2)

Spec: `docs/superpowers/specs/2026-09-25-voice-eval-design.md` — đọc mục 3, 4, 6, 7 trước khi làm.
Phạm vi được sửa: xem bảng mục 6. Không đụng `frontend/`.

## Task 0 — Spike quyền Speech Recognition (làm trước, báo kết quả sớm)
- Build `~/jarvis/ear` (`swift build -c release`; nếu cần app bundle thì `ear/make-app.sh`).
- Viết bản tối thiểu của `--transcribe-file`, chạy thử từ terminal trên file tạo bằng
  `say -v Samantha "Jarvis, open Safari" -o /tmp/voice-x.aiff`.
- Xác định cách gọi chạy được (binary trần hay binary trong `Jarvis Ear.app`) và ghi lại.
- Nếu bị TCC chặn mà không có cách nào chạy không cần người bấm: DỪNG, báo cáo lại.

## Task 1 — `jarvis-ear --transcribe-file` hoàn chỉnh (`~/jarvis/ear`)
- Parse cờ mới trong `Args` (`main.swift`); nhánh file-mode chạy trước mọi logic socket/micro.
- File mới `Sources/jarvis-ear/FileTranscriber.swift`: AVAssetReader → PCM buffers → request dùng
  chung cấu hình với `Recognizer` (tách hàm `makeRequest(contextualStrings:)` dùng cho cả hai).
- `command`/`wake_detected` qua `WakeDetector` như spec 3.2; JSON/mã lỗi đúng spec 3.1; giới hạn 55 s; timeout 60 s.
- Test logic thuần trong `Tests/JarvisEarCoreTests`; chạy `swift run JarvisEarCoreTests`.
- E2E: aiff + m4a (`afconvert -f mp4f -d aac`). Commit chỉ `ear/` trong repo `~/jarvis`.

## Task 2 — `scoring.py` (TDD)
- Viết `backend/tests/test_voice_scoring.py` trước: normalizer (dấu câu, apostrophe, `%`, số → chữ,
  okay→ok), WER/alignment (eq/sub/del/ins), CER bỏ khoảng trắng, reference rỗng, corpus WER, wake_expected.
- Rồi cài `backend/app/services/voice_eval/scoring.py` (hàm thuần, không dependency mới).

## Task 3 — Repository + schema + adapter Jarvis
- `repositories/voice_eval.py` với `ensure_voice_tables()` (CREATE TABLE IF NOT EXISTS), gọi trong `app/main.py`.
- `schemas/voice_eval.py`; `services/voice_eval/jarvis.py`: đọc config TOML (tomllib), dựng lệnh, chạy subprocess
  timeout 90 s, parse JSON; `runner` inject được; `engine_status()` cho `GET /voice/engine`.

## Task 4 — API + run nền
- `api/routes/voice_eval.py` đúng bảng 4.5, đăng ký trong `api/main.py`. Upload lưu vào
  `backend/voice_uploads/<slug>/` (thêm vào `.gitignore`), kiểm đuôi file + 25 MB.
- `engine.py`: thread nền chạy tuần tự, cập nhật `done_count`, tính số liệu cấp run như 4.4.
- `backend/tests/test_voice_api.py` với runner giả: upload → annotate → run → poll → results → compare → delete set (file bị xoá).
- Chạy test: `cd backend && PYTHONPATH=.. ../.venv/bin/pytest tests/test_voice_*.py -q`.

## Task 5 — Chạy thật
- Restart backend (uvicorn :8000 chạy KHÔNG `--reload`), gọi `GET /voice/engine` → available true,
  tạo run thật trên file của `say` và dán kết quả WER vào báo cáo cuối.

Commit sau mỗi task, chỉ `git add` đúng file của mình. Khi xong, báo cáo ngắn: đã làm gì, lệnh test + kết quả, lệch khỏi spec (nếu có).
