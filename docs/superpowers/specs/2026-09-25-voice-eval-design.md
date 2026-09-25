# Voice Eval — đo độ chính xác nhận diện giọng nói của Jarvis

Ngày: 2026-09-25 · Trạng thái: đã duyệt thiết kế, đang giao việc

## 1. Mục tiêu

Kiểm tra **Jarvis nghe có đúng không**: so câu người dùng thực sự nói (reference,
tự gán nhãn tay) với câu Jarvis nhận diện được (hypothesis), trên các file audio
upload (mp3 / mp4 / m4a / wav). Chỉ tiếng Anh.

Nguồn hypothesis PHẢI là đúng pipeline của Jarvis: `Jarvis Ear` (Swift) →
`SFSpeechRecognizer` (locale, `contextualStrings` = wake words,
`addsPunctuation = false`, `requiresOnDeviceRecognition = false`) → `WakeDetector`.
Không gọi API ASR nào khác.

Ngoài phạm vi đợt 1: ghi âm lượt nói thật khi đang dùng Jarvis (đợt 2), ngôn ngữ
khác tiếng Anh, clip dài hơn 55 giây.

## 2. Kiến trúc

```text
Frontend (Voice Eval pages) ──REST──> Backend voice_eval (FastAPI)
                                         │  lưu file: backend/voice_uploads/<slug>/<clip_id>.<ext>
                                         │  lưu metadata/kết quả: Postgres (voice_*)
                                         │  run nền (threading.Thread, tuần tự từng clip)
                                         └─subprocess─> jarvis-ear --transcribe-file <path> ... (JSON 1 dòng)
                                                          AVAssetReader → PCM → SFSpeechAudioBufferRecognitionRequest
                                                          → final transcript → WakeDetector → command
```

## 3. Phần Jarvis — chế độ `--transcribe-file` (repo `~/jarvis`, chỉ thư mục `ear/`)

### 3.1 Hợp đồng CLI

```bash
jarvis-ear --transcribe-file <path> [--locale en-US] [--wake jarvis,javis] \
           [--silence-ms 800] [--follow-ms 5000]
```

- Không kết nối socket, không mở micro, không gửi event cho daemon.
- In **đúng một dòng JSON** ra stdout rồi thoát. Log phụ (nếu có) ra stderr.
- Thành công (exit 0):

```json
{"ok": true, "transcript": "jarvis open safari", "command": "open safari",
 "wake_detected": true, "engine": "SFSpeechRecognizer", "on_device": false,
 "locale": "en-US", "duration_ms": 2310, "elapsed_ms": 1840}
```

  Không có tiếng nói → `ok: true`, `transcript: ""`, `command: null`, `wake_detected: false`.
- Lỗi (exit 1): `{"ok": false, "error": "<code>", "message": "<chi tiết>"}` với code ∈
  `file_not_found`, `unsupported_audio`, `clip_too_long` (> 55 s), `speech_permission_denied`,
  `locale_unsupported`, `recognition_failed`, `timeout` (quá 60 s).

### 3.2 Cách làm

- Giải mã bằng `AVAsset` + `AVAssetReader` (track audio đầu tiên, output Linear PCM float32 mono),
  chuyển thành các `AVAudioPCMBuffer` rồi `append` vào `SFSpeechAudioBufferRecognitionRequest`
  với **đúng các cờ** như `Recognizer.startSessionOnMain()`; sau cùng `endAudio()` và chờ `isFinal`.
  Tách hàm tạo request dùng chung để cấu hình không trôi giữa live và file.
- Lấy `bestTranscription.formattedString` của kết quả final làm `transcript`.
- `command`/`wake_detected`: tạo `WakeDetector` với cùng tham số, `feed(transcript:, nowMs: 0)`,
  rồi `tick(nowMs: silenceMs + followMs + 1)` để xả; lấy `.wake` / `.command(text)` từ các event.
- Quyền Speech Recognition (TCC): nhiệm vụ đầu tiên là spike xác nhận chạy được khi gọi
  từ terminal/subprocess. Nếu binary trần bị chặn, dùng binary trong bundle
  `ear/.build/Jarvis Ear.app/Contents/MacOS/jarvis-ear` (đã được cấp quyền). Ghi kết luận vào
  `ear/README` hoặc phần ghi chú của commit.
- Test: logic thuần (ví dụ hàm rút `command` từ transcript final) trong `JarvisEarCoreTests`.
  E2E thủ công: `say -v Samantha "Jarvis, open Safari" -o /tmp/x.aiff && afconvert -f mp4f -d aac /tmp/x.aiff /tmp/x.m4a`
  rồi chạy CLI trên file `.aiff` và `.m4a`.

## 4. Phần backend AI-Evaluation — module `voice_eval`

### 4.1 File

- `backend/app/api/routes/voice_eval.py` (router, đăng ký trong `api/main.py`)
- `backend/app/services/voice_eval/` — `handlers.py` (nghiệp vụ), `engine.py` (chạy run nền),
  `jarvis.py` (adapter subprocess + đọc `~/.config/jarvis/config.toml`), `scoring.py` (chuẩn hoá + WER/CER + alignment, hàm thuần)
- `backend/app/repositories/voice_eval.py` — SQL + `ensure_voice_tables()` gọi trong `app/main.py` lúc startup (giống `ensure_results_table`)
- `backend/app/schemas/voice_eval.py`
- `backend/tests/test_voice_scoring.py`, `backend/tests/test_voice_api.py`
- File audio: `backend/voice_uploads/<slug>/<clip_id>.<ext>` (thêm vào `.gitignore`)

### 4.2 Cấu hình

- `JARVIS_EAR_BIN` (env), mặc định `~/jarvis/ear/.build/Jarvis Ear.app/Contents/MacOS/jarvis-ear`.
- `JARVIS_CONFIG` (env), mặc định `~/.config/jarvis/config.toml` — đọc `locale`, `wake_words`,
  `silence_ms`, `follow_ms` để truyền cho CLI; chụp lại thành `jarvis_config` của mỗi run.
- Adapter nhận một `runner` có thể inject để test không cần binary thật.

### 4.3 Bảng Postgres

```sql
voice_sets    (id text pk, project_slug text, name text, created_at timestamptz)
voice_clips   (id text pk, set_id text fk, project_slug text, filename text, stored_path text,
               mime text, size_bytes int, reference text null, annotated_at timestamptz null,
               created_at timestamptz)
voice_runs    (id text pk, set_id text fk, project_slug text, name text,
               status text  -- queued|running|done|failed
               , jarvis_config jsonb, clips_total int, done_count int, error_count int,
               wer real null, cer real null, wake_accuracy real null, error text null,
               created_at timestamptz, finished_at timestamptz null)
voice_results (id text pk, run_id text fk on delete cascade, clip_id text,
               hypothesis text null, command text null, wake_detected bool null, wake_expected bool null,
               ref_words int, subs int, dels int, ins int, wer real null, cer real null,
               alignment jsonb, engine_meta jsonb, error text null, latency_ms int null)
```

Xoá set → xoá clip, run, result và file audio.

### 4.4 Chấm điểm (`scoring.py`)

- Chuẩn hoá tiếng Anh (áp dụng cho cả reference lẫn hypothesis): Unicode NFKC → lowercase →
  `%` → ` percent` → bỏ dấu câu (giữ apostrophe nằm giữa từ, ví dụ `don't`) → mở rộng viết tắt
  theo bảng cố định: `what's, that's, there's, it's, he's, she's, where's, who's, how's` → `… is`,
  `let's` → `let us`, `can't`/`cannot` → `can not`, `won't` → `will not`, `shan't` → `shall not`, còn lại
  hậu tố `n't` → ` not`, `'m` → ` am`, `'re` → ` are`, `'ve` → ` have`, `'ll` → ` will`, `'d` → ` would`
  (không mở rộng `'s` sở hữu như `john's`) → số nguyên
  0–9999 thành chữ (`40` → `forty`, `2026` → `two thousand twenty six`; tự viết, không thêm dependency)
  → `okay` → `ok` → gộp khoảng trắng.
- WER: Levenshtein theo từ, trả về `subs, dels, ins, ref_words, wer` và `alignment` là danh sách
  `{"op": "eq"|"sub"|"del"|"ins", "ref": str|null, "hyp": str|null}`.
  Reference rỗng: hyp rỗng → wer 0; hyp khác rỗng → wer = null và ghi `error = "empty_reference"`.
- CER: Levenshtein theo ký tự trên chuỗi đã chuẩn hoá, **đã bỏ khoảng trắng**.
- `wake_expected` = reference đã chuẩn hoá có chứa một wake word (so theo cả token).
- Cấp run: **WER corpus** = Σ(S+D+I) / Σ ref_words (không lấy trung bình các clip);
  CER tính tương tự theo ký tự; `wake_accuracy` = tỉ lệ clip có `wake_detected == wake_expected`.
  Clip bị lỗi engine không được đưa vào tử số lẫn mẫu số, chỉ tăng `error_count`.

### 4.5 Hợp đồng API

Tiền tố là `/api/projects/{slug}/voice`. Quyền giữ mặc định: GET cần Viewer, ghi cần Editor.
Ngày giờ theo ISO 8601.

| Method & path | Body / query | Trả về |
|---|---|---|
| `GET /voice/engine` | – | `{available: bool, bin_path, config: {locale, wake_words, silence_ms, follow_ms}, error: str\|null}` (`available` = binary tồn tại và chạy được) |
| `GET /voice/sets` | – | `[{id, name, clips_total, annotated_count, last_run: {id, name, wer, status, created_at}\|null, created_at}]` |
| `POST /voice/sets` | `{name}` | set (201) |
| `GET /voice/sets/{set_id}` | – | `{id, name, created_at, clips: [Clip]}` |
| `PATCH /voice/sets/{set_id}` | `{name}` | set |
| `DELETE /voice/sets/{set_id}` | – | `{ok: true}` |
| `POST /voice/sets/{set_id}/clips` | multipart, field `files` lặp lại cho mỗi file | `{clips: [Clip], rejected: [{filename, reason}]}` (201). Chỉ nhận `.mp3 .mp4 .m4a .wav`, mỗi file tối đa 25 MB |
| `PATCH /voice/clips/{clip_id}` | `{reference: str\|null}` | Clip (đặt `annotated_at` khi reference khác rỗng) |
| `DELETE /voice/clips/{clip_id}` | – | `{ok: true}` |
| `GET /voice/clips/{clip_id}/audio` | – | nội dung file (FileResponse, đúng mime) |
| `POST /voice/sets/{set_id}/runs` | `{name?: str, only_annotated?: bool = true}` | Run (201, status `queued`). 409 khi không có clip nào đã gán nhãn; 503 khi engine không sẵn sàng |
| `GET /voice/runs` | `?set_id=` | `[Run]` (mới nhất trước) |
| `GET /voice/runs/{run_id}` | – | `{...Run, results: [Result]}` |
| `DELETE /voice/runs/{run_id}` | – | `{ok: true}` |
| `GET /voice/compare` | `?runs=a,b` (2–4 id, cùng set) | `{runs: [Run], clips: [{clip_id, filename, reference, results: {<run_id>: Result}}]}` |

```ts
Clip   = {id, set_id, filename, mime, size_bytes, reference: string|null, annotated_at, created_at}
Run    = {id, set_id, name, status, jarvis_config, clips_total, done_count, error_count,
          wer, cer, wake_accuracy, error, created_at, finished_at}
Result = {clip_id, filename, reference, hypothesis, command, wake_detected, wake_expected,
          ref_words, subs, dels, ins, wer, cer, alignment: [{op, ref, hyp}], error, latency_ms}
```

Run chạy **tuần tự** (Apple recognizer không chạy song song ổn định), mỗi lần gọi CLI timeout
90 giây. Frontend poll `GET /voice/runs/{id}` cho tới khi `status ∈ {done, failed}`.

## 5. Phần frontend — Voice Eval

Theo theme Kiln (`docs/superpowers/specs/2026-09-18-kiln-ui-design.md`): dùng component chung
(PageHeader, DataState, StatusPill, ConfirmDialog, Toaster), CSS riêng trong
`frontend/src/assets/pages/voice.css`, **không** sửa `design-system.css`.

### 5.1 Route & điều hướng

Thêm các route sau vào `App.jsx`. Route tĩnh phải đứng trước route có tham số:

- `${BASE}/voice` → `VoiceEval.jsx`: danh sách Voice set kèm banner trạng thái engine
  (Jarvis ear sẵn sàng hay chưa, locale, wake words); nút **New voice set**.
- `${BASE}/voice/compare?runs=a,b` → `VoiceCompare.jsx`
- `${BASE}/voice/sets/:setId` → `VoiceSetDetail.jsx`
- `${BASE}/voice/runs/:runId` → `VoiceRunDetail.jsx`

Sidebar: thêm mục **Voice Eval** vào nhóm Runs, đặt ngay sau Offline Eval.

### 5.2 Màn hình

- **VoiceSetDetail** — có 2 tab:
  - **Clips / Annotate:**
    - vùng kéo-thả upload nhiều file, hiện rõ file bị từ chối kèm lý do;
    - danh sách clip bên trái, có đánh dấu clip đã gán nhãn;
    - panel bên phải gồm trình phát audio và ô nhập reference, tự lưu khi blur hoặc bấm `Ctrl/⌘+Enter`;
    - phím tắt: `Space` play/pause khi con trỏ không nằm trong ô nhập, `Alt+↓` / `Alt+↑` chuyển clip, `Ctrl/⌘+Enter` lưu rồi sang clip kế tiếp;
    - thanh tiến độ "đã gán nhãn x/y".
  - **Runs:** danh sách các run của set, nút **Run with Jarvis** (bị khoá khi engine không sẵn sàng hoặc chưa có nhãn nào), chọn 2 run để **Compare**.
- **VoiceRunDetail:**
  - thẻ số liệu: WER, CER, Wake accuracy, số clip lỗi, locale/wake words của run;
  - thanh tiến độ khi run đang chạy (poll mỗi 1,5 giây);
  - bảng clip sắp theo WER giảm dần, lọc được "chỉ clip sai" và "chỉ clip lỗi";
  - mở một dòng để xem trình phát audio, reference, hypothesis và **diff theo từ** vẽ từ `alignment`: `sub` gạch reference + hiện hypothesis, `del` gạch đỏ, `ins` tô xanh; kèm command và wake detected/expected.
- **VoiceCompare:** bảng WER/CER/wake của từng run, rồi danh sách clip có kết quả khác nhau giữa các run (mặc định chỉ hiện clip mà WER khác nhau), mỗi cột run có một diff.

### 5.3 Audio

`<audio>` không gắn được Bearer token. Vì vậy frontend lấy audio qua `request()` có auth,
nhận blob, tạo URL bằng `URL.createObjectURL`, và gọi `revokeObjectURL` khi đổi clip hoặc unmount.

### 5.4 API client & mock

- Thêm `api.voice*` vào `frontend/src/utils/api.js`, bám đúng hợp đồng ở mục 4.5.
  Upload dùng `FormData` (không set Content-Type).
- Trong lúc backend chưa xong: `frontend/src/components/voice/mockVoiceApi.js` trả dữ liệu mẫu
  đúng schema, bật bằng `VITE_VOICE_MOCK=1`. Tắt mock thì chạy API thật.

## 6. Phân công (Herdr, tab `wC:t1`)

| Panel | Tên agent | Phạm vi được sửa |
|---|---|---|
| `wC:p2` | `voice-core` | `~/jarvis/ear/**`; `backend/app/**/voice_eval*`, `backend/app/services/voice_eval/**`, `backend/tests/test_voice_*`, dòng đăng ký router trong `backend/app/api/main.py`, dòng `ensure_voice_tables()` trong `backend/app/main.py`, `.gitignore` |
| `wC:p3` | `voice-ui` | `frontend/src/pages/Voice*.jsx`, `frontend/src/components/voice/**`, `frontend/src/assets/pages/voice.css`, `frontend/src/App.jsx`, `frontend/src/components/Sidebar.jsx`, `frontend/src/utils/api.js` |
| `wC:p1` | điều phối (Claude) | spec, review, test tích hợp end-to-end |

Luật chung:
- Hai panel làm chung một working tree trên `main`. Chỉ `git add <đường dẫn cụ thể>` thuộc phạm vi của mình, **không** dùng `git add -A` hoặc `git add .`, không sửa file ngoài phạm vi. Cần đổi hợp đồng API thì dừng lại và báo panel điều phối.
- Repo `~/jarvis` đang có agent khác sửa `hud/` và `scripts/`, nên chỉ commit `ear/`.
- Commit nhỏ, message theo kiểu repo (`feat(voice): …`).

## 7. Tiêu chí hoàn thành

1. `jarvis-ear --transcribe-file` chạy được với file do `say` tạo (aiff và m4a), in đúng JSON; transcript của "Jarvis, open Safari" có wake_detected = true và command chứa "open safari".
2. `pytest backend/tests/test_voice_*` đều pass: normalizer, WER/CER/alignment trên các ca biết trước, corpus WER, API upload → annotate → run (runner giả) → results → compare.
3. `npm run build` pass. Chạy UI với API thật: tạo set, upload 3 file, gán nhãn, run, xem được diff và so sánh được 2 run.
