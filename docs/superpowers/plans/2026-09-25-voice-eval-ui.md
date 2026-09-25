# Plan — voice-ui (panel wC:p3)

Spec: `docs/superpowers/specs/2026-09-25-voice-eval-design.md` — đọc mục 4.5 (hợp đồng API), 5, 6, 7.
Theme: `docs/superpowers/specs/2026-09-18-kiln-ui-design.md`. Phạm vi được sửa: bảng mục 6. Không đụng `backend/`.
Backend đang được panel `voice-core` làm song song — code theo hợp đồng, dùng mock cho tới khi API có thật.

## Task 1 — API client + mock
- Thêm các hàm `voice*` vào `api` trong `frontend/src/utils/api.js` (theo mẫu các hàm có sẵn, dùng `p()` cho path project).
  Upload: `FormData` với field `files`; audio: request có auth trả blob.
- `frontend/src/components/voice/mockVoiceApi.js`: dữ liệu mẫu đúng schema (1 engine, 2 set, clip có/không nhãn,
  2 run done + 1 running tăng dần `done_count`, alignment đủ 4 op). Bật bằng `VITE_VOICE_MOCK=1`.
  Một chỗ chọn nguồn duy nhất, ví dụ `components/voice/voiceApi.js`.

## Task 2 — Route + Sidebar + VoiceEval (danh sách set)
- Route theo spec 5.1 (route tĩnh trước route tham số); mục **Voice Eval** trong nhóm Runs sau Offline Eval.
- `pages/VoiceEval.jsx`: banner engine, bảng set (tên, clip, đã gán nhãn, WER run gần nhất), New set, xoá (ConfirmDialog).

## Task 3 — VoiceSetDetail: upload + annotate
- Component tách nhỏ trong `components/voice/`: `AudioDropzone`, `ClipList`, `AnnotatePanel`, `useAudioBlob` (object URL + revoke).
- Phím tắt và tự lưu theo spec 5.2; tiến độ gán nhãn.
- Tab Runs: danh sách run, **Run with Jarvis** (khoá đúng điều kiện), chọn 2 run → Compare.

## Task 4 — VoiceRunDetail + WordDiff
- `components/voice/WordDiff.jsx` vẽ từ `alignment`; thẻ số liệu; poll 1,5 s khi queued/running; lọc/sắp xếp; mở dòng xem audio + diff.

## Task 5 — VoiceCompare
- Bảng số liệu từng run + danh sách clip khác nhau (mặc định chỉ WER khác), mỗi run một cột diff.

## Task 6 — Kiểm tra
- `cd frontend && npm run build` pass; chạy mock `VITE_VOICE_MOCK=1 npx vite --port 5176` và chụp các màn bằng
  `SHOOT_EMAIL=ui-review@example.com SHOOT_SLUG=travel node _clone_assets/shoot.mjs <outDir> <route…>` (mật khẩu trong memory: KilnReview2026!)
  hoặc tự kiểm bằng trình duyệt; kiểm cả khung hẹp (mobile).
- CSS chỉ trong `assets/pages/voice.css` (import từ page), không sửa `design-system.css`.

Commit sau mỗi task, chỉ `git add` đúng file của mình. Khi xong, báo cáo ngắn: màn đã làm, đường dẫn ảnh chụp, lệnh build + kết quả, lệch khỏi spec (nếu có).
