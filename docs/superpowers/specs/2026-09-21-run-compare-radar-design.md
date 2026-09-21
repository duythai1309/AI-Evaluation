# Đợt 2 — Bảng so sánh radar, Assistant dock, rà chi tiết Kiln

Ngày: 2026-09-21. Trạng thái: đã duyệt. Kế thừa spec đợt 1:
`docs/superpowers/specs/2026-09-18-kiln-ui-design.md` (tokens, component chung, luật phân vùng,
công cụ chụp màn hình, ảnh Kiln thật ở `/tmp/kiln-ref/`). Luật cũ vẫn áp dụng, trừ chỗ spec này nói khác.

## A. Bảng so sánh radar — `Runs › Compare`

Mẫu: ảnh radar của Kiln (lục giác, nhiều cấu hình, legend phải, badge "NEW BEST").

### A1. Backend — `GET /api/projects/{slug}/offline-evals/compare?runs=a,b,c`

- File: `backend/app/services/run_eval/compare.py` (mới) + route trong `backend/app/api/routes/run_eval.py`
  ngay dưới `compare-judges` (route tĩnh phải đứng TRƯỚC `/{run_id}`).
- Không gọi LLM. Đọc `repositories.offline_eval.find_results(run_id)` (cột `criteria_scores` JSON
  `{evaluator_code: score 0–1}`) và metadata run như `judge_compare._load_runs`.
- Ràng buộc: 2 ≤ số run ≤ 8; id không thuộc project → 400 với message tiếng Việt.
- Response:

```json
{
  "axes": [{"code": "accuracy", "label": "Accuracy"}],
  "series": [{
    "run_id": "run-…", "name": "…", "dataset": "…", "dataset_code": "…",
    "evaluator_set": "…", "status": "done", "created_at": "…",
    "scores": {"accuracy": 0.72},
    "coverage": {"accuracy": 10},
    "overall": 0.68
  }],
  "best_run_id": "run-…"
}
```

- `axes`: union evaluator code của mọi run, sắp theo thứ tự xuất hiện trong evaluation set của run
  đầu tiên rồi bổ sung phần còn lại theo alphabet. `label` = tên evaluator (tra bảng evaluators;
  không có thì Title Case của code).
- `scores[code]` = trung bình `criteria_scores[code]` trên các row có giá trị số; không có row nào
  → `null`. `coverage[code]` = số row góp điểm.
- `overall` = trung bình các trục khác `null` (trọng số bằng nhau); mọi trục `null` → `null`.
- `best_run_id`: `overall` cao nhất; hoà → `created_at` mới nhất; tất cả `null` → `null`.
- Test: `backend/tests/test_run_compare.py` — gộp điểm, trục thiếu, best/hoà, validate run id.
  Chạy: `cd backend && ../.venv/bin/pytest tests/test_run_compare.py -q`.

### A2. Frontend — trang `/projects/:slug/runs/compare?runs=a,b,c`

- Route trong `App.jsx` (đặt TRƯỚC `${BASE}/runs/:runId`). Page `src/pages/RunCompare.jsx`.
- `api.js`: `compareRuns(runIds)`.
- Component mới (thư mục `src/components/compare/`):
  - `RadarChart.jsx` — SVG thuần, props `{axes, series, hidden:Set, bestId, onHover}`;
    n trục ≥ 3, lưới 5 vòng đa giác nhạt (`#e5e7eb`), trục mờ, nhãn trục ngoài 14px xám
    (nhiều chữ → 2 dòng), đa giác mỗi series (fill 6%, stroke 2px), chấm r=5 tại đỉnh,
    trục `null` → bỏ điểm đó (đa giác hở). Màu: best `--primary #415CF5`; series khác lấy
    lần lượt `#7dc4e8`, `#c9c9cf`, `#d9d9de`, `#e6e6ea`… (như ảnh Kiln: một đường nổi, còn lại nhạt).
    Hover đỉnh → tooltip "tên run · trục · 0.72 (n rows)".
  - `CompareLegend.jsx` — hàng: chấm màu + tên run (+ dataset nhỏ); bấm để ẩn/hiện (mờ 40% khi ẩn);
    run best có badge `NEW BEST` (pill nền `rgb(65 92 245/.12)` chữ primary 12px 600, letter-spacing).
  - `CompareTable.jsx` — bảng run × evaluator + cột Tổng; ô cao nhất mỗi cột in đậm; `null` → "—".
  - `radarMath.js` — thuần hàm: `polygonPoints(values, cx, cy, r)`, `axisLabelPos`, `pickBest`;
    test `frontend/tests/radarMath.test.js` (node --test).
- Layout trang: PageHeader (breadcrumb `Runs ›`, title "So sánh run", subtitle "N run · dataset X",
  action `secondary-button` "Chọn run khác" mở drawer liệt kê run `done` với checkbox, tối đa 8).
  Body: grid 2 cột (radar 1fr | legend 320px), dưới là bảng. < 960px xếp dọc. n trục < 3 → ẩn
  radar, hiện callout "Cần ≥ 3 evaluator để vẽ radar" + bảng.
- Lối vào: Offline Eval — nút `primary-button` "So sánh (N)" cạnh nút so sánh judge khi
  `picked.length ≥ 2`; Run Detail — action `secondary-button` "So sánh với run khác" → trang
  Compare với run hiện tại đã chọn, drawer mở sẵn.
- CSS: `src/assets/pages/runs.css` (khu Runs).

## B. Assistant dock — như ChatBar của Kiln

- Bỏ cửa sổ nổi: xoá `floatingFrame.js`, `tests/floatingFrame.test.js`, logic kéo/thả/resize
  trong `AssistantPanel.jsx`; xoá `.assistant-panel{position:fixed…}` cũ.
- Panel thành cột phải: `aside.assistant-dock` là con của `.portal-shell` sau `main.portal-main`
  (render trong `Layout.jsx` khi `assistant.open`), width 380px, card trắng bo 24px, viền 1px,
  shadow-md, margin 24px 24px 24px 0, cao `calc(100dvh - 48px)`, sticky top 24px; nội dung
  (header "Assistant" 18px/500 + nút X tròn, body cuộn, composer ở đáy bo 8px) giữ nguyên logic.
- `.portal-content` co lại tự nhiên (flex). < 1280px: dock phủ toàn bộ như drawer phải
  (fixed, width min(420px, 100vw), scrim `rgb(0 0 0/.4)`).
- Nút "AI Evalain" ở sidebar bật/tắt; trạng thái mở nhớ `localStorage['eval-platform:assistant-open']`.
- Test hiện có về assistant (context/approval) không đổi; thêm test nhỏ cho helper
  đọc/ghi trạng thái mở nếu tách hàm.

## C. Rà chi tiết theo Kiln

Mỗi worker mở Kiln thật (`http://localhost:8757`, project "Evaluation", task "Trip Planner")
hoặc `/tmp/kiln-ref/*.png`, chụp trang của mình bằng `shoot.mjs`, đối chiếu và sửa:
detail/drawer/modal/wizard còn lệch (spacing, radius, font size, màu cũ), empty state dùng
`.empty-intro`, breadcrumb đủ cấp, responsive < 960px không vỡ, không còn hex đỏ cũ.

## D. Phân công

| Panel | Việc | Phạm vi file | CSS |
|---|---|---|---|
| p7 (claude) | A1 + A2 | `backend/app/services/run_eval/compare.py`, route `run_eval.py`, `backend/tests/test_run_compare.py`, `src/pages/RunCompare.jsx`, `src/components/compare/*`, `src/utils/api.js` (thêm 1 hàm), `App.jsx` (thêm 1 route), `OfflineEval.jsx` + `RunDetail.jsx` (chỉ thêm nút) | `pages/runs.css` |
| p4 (codex) | B, rồi C khu Data/Auth/Projects | `src/features/assistant/*`, `tests/floatingFrame.test.js` (xoá), `Layout.jsx` + `Sidebar.jsx` (**chỉ** phần mount/toggle assistant), khu p4 cũ | `pages/data.css` |
| p2 (codex) | C khu Workspace/Setup và Runs/Production (trừ file p7 đang sửa) | khu p2 + p3 cũ, **không** đụng `OfflineEval.jsx`, `RunDetail.jsx`, `api.js`, `App.jsx` | `pages/setup.css`, `pages/runs.css` (chỉ append phần có comment `/* p2 */`) |
| p1 (tôi) | spec, review ảnh, `kiln-theme.css` (lề cho dock nếu cần), merge, commit | — | — |

Luật thêm: không đổi API hiện có; không thêm dependency; `npm run build && npm test` và
`pytest tests/test_run_compare.py` phải pass; tài khoản chụp ảnh riêng từng panel (spec đợt 1 mục 6);
không commit — panel 1 commit.
