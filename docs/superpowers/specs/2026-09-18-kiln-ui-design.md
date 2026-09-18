# Kiln-style UX/UI cho AI Evaluation — Design spec

Ngày: 2026-09-18. Trạng thái: đã duyệt. Phạm vi: **theme + khung layout**, giữ nguyên
cấu trúc nav, nội dung và nhãn tiếng Việt. Không làm dark mode (Kiln chỉ có light).

Nguồn tham chiếu (repo `Kiln-AI/Kiln`, `app/web_ui`): `tailwind.config.js` (DaisyUI
theme `kilntheme`), `app.css`, `routes/(app)/+layout.svelte`, `routes/(app)/app_page.svelte`,
`lib/ui/dialog.svelte`, `lib/ui/settings_item.svelte`, `lib/ui/settings_header.svelte`,
`lib/ui/callout_card.svelte`, `lib/ui/intro.svelte`. DaisyUI 4 defaults cho phần còn lại.

## 1. Tokens (đã khai trong `frontend/src/assets/kiln-theme.css`)

| Token | Giá trị | Ghi chú |
|---|---|---|
| `--font-sans` | `InterVariable, Inter, system-ui, sans-serif` | font self-host `public/fonts/` |
| `--primary` / `--primary-hover` | `#415CF5` / `#3049d6` | nút chính, link, focus ring |
| `--secondary` | `#131517` | badge secondary, nút đen |
| `--accent` = `--destructive` | `#E74D31` | error / xoá |
| `--neutral` / `--neutral-content` | `#e7e5e4` / `#131517` | **nút mặc định** (btn không modifier), nav active |
| `--base-100` / `--base-200` / `--base-300` | `#fff` / `#F5F5F5` / `#bebebe` | nền card / nền trang / viền đậm |
| `--base-content` | `#161616` | chữ chính |
| `--muted-foreground` | `#6b7280` (gray-500) | chữ phụ |
| `--border` | `#e5e7eb` (gray-200) | hairline |
| `--success` `--warning` `--info` | `#33B79D` `#F4B544` `#D7AAF9` | + `*-content` |
| `--radius-btn` | `8px` | btn, input, select |
| `--radius-box` | `16px` | card, modal, panel |
| `--radius-badge` | `999px` | badge, pill |
| `--shadow-md` | `0 4px 6px -1px rgb(0 0 0/.1), 0 2px 4px -2px rgb(0 0 0/.1)` | card nội dung chính |
| `--shadow-sm` | `0 1px 2px 0 rgb(0 0 0/.05)` | card thường |

Tokens cũ (`--foreground`, `--muted`, `--card`, `--ring`, `--radius-*`, `--sidebar-*`,
`--success-bg/fg`, …) **vẫn tồn tại** nhưng được map sang giá trị Kiln, nên CSS cũ
dùng chúng tự đổi màu. Chỉ CSS hardcode hex (ví dụ `#e40014`, `#991b1b`, `rgba(15,23,42,…)`)
mới cần sửa tay.

## 2. Khung layout

```
body (bg #F5F5F5)
└─ .portal-shell (flex row)
   ├─ aside.portal-sidebar   width 224px, bg trong suốt, KHÔNG border, padding 12px
   │   ├─ .sidebar-brand      logo 28px + wordmark 20px font-light, không border-bottom
   │   ├─ .sidebar-project    nút 2 dòng (tên project / vai trò), hover bg #e7e5e4, radius 6px
   │   ├─ nav .sidebar-nav    nhóm có title 11px uppercase xám; item 12px, h 32px, radius 8px,
   │   │                      icon 20px stroke 1.5; active: bg #e7e5e4 chữ đen, không thanh đỏ
   │   └─ .sidebar-user       ghim đáy (mt-auto)
   └─ main.portal-main (flex 1, padding 24px 24px 24px 0)
      └─ .portal-content    card trắng: radius 24px, border 1px, shadow-md,
                             padding 32px 48px; min-height calc(100dvh - 48px)
         └─ <page>          bắt đầu bằng <PageHeader/> rồi nội dung (margin-top 32px)
```

Mobile (< 1024px): sidebar thành drawer (giữ cơ chế hiện có), card nội dung padding 16px,
radius 16px. Thu gọn sidebar (toggle hiện có) → 64px chỉ icon.

## 3. Page header (`PageHeader.jsx`)

Props: `breadcrumbs?[{label,to}]`, `title`, `subtitle?`, `description?` (= sub_subtitle),
`actions?`, `eyebrow?` (deprecated → render như breadcrumb 1 cấp).

- breadcrumbs: 14px, xám, phân cách `›`, cách title 8px
- h1: **24px / 700 / line-height 32px**
- subtitle: 16px / 500, margin-top 4px
- description: 14px / 300 (light), màu xám, margin-top 4px
- actions: flex gap 8px bên phải, nút `btn` cao 48px (`md`), padding ngang 24px
- Sau header: **margin-bottom 32px**

## 4. Component chung (đã restyle trong `kiln-theme.css`, chỉ dùng class — không sửa CSS)

| Class | Kiểu Kiln |
|---|---|
| `.primary-button` | btn-primary: bg `#415CF5`, chữ trắng, h 40px (`btn-mid`), px 24px, radius 8px, 600 |
| `.secondary-button` | btn mặc định: bg `#e7e5e4`, chữ `#131517`, **không viền**, h 40px, radius 8px |
| `.link-button` | link màu primary, 500 |
| `.ghost-button` (mới) | trong suốt, hover bg `#f5f5f5` |
| `.danger-button` (mới) | bg `#E74D31` chữ trắng |
| `.btn-sm` (modifier mới) | h 32px, px 12px, 12px |
| `.ds-input`, `.ds-select`, `.ds-textarea`, `input/select/textarea` trong `.modal-field` | h 48px (textarea auto), radius 8px, border `rgb(22 22 22/.2)`, focus: outline 2px `primary` offset 2px |
| `.workspace-panel`, `.table-shell`, `.field-card`, `.eval-card` | card: radius 16px, border `#e5e7eb`, shadow-sm, bg trắng, padding 24px |
| `.callout` (mới) | bg `rgb(65 92 245/.05)`, border `rgb(65 92 245/.3)`, radius 6px, icon tròn 36px |
| `table`/`th`/`td` | th 12px 700 màu `rgb(22 22 22/.6)` nền trắng; td 14px; row border-b `#F5F5F5`; hover row bg `#F5F5F5`; padding 12px 16px |
| `.status-pill`, `.state-badge`, `.meta-chip`, `.member-role` | badge: radius 999px, 12px 500, h 24px, màu theo trạng thái (success/warning/error/info Kiln) |
| `.modal-backdrop` | bg `rgb(0 0 0/.4)` |
| `.prototype-modal` | radius 16px, max-w 512px (`wide` = 768px), padding 24px, shadow-xl |
| `.modal-header h2` | 18px / 500; nút đóng: tròn 32px ghost góc phải |
| `.modal-footer` | không border-top, gap 8px, nút canh phải |
| `.drawer-panel` | radius trái 24px, shadow-xl, không border |
| `.tabs` / `.tab` | tabs-bordered: chữ 14px, border-bottom 2px primary khi active |
| `.settings-list` / `.settings-row` (mới) | hàng py 16px px 24px hover `#f9fafb` radius 8px; tên 16px 500; mô tả 14px 300 xám; nút phải min-w 192px |
| `.section-header` (mới) | h2 18px 500 + border-bottom, padding-bottom 12px |
| `.empty-intro` (mới) | max-w 300px giữa, icon, title 18px 500, text light, nút dọc |

## 5. Phân công & luật làm việc

Giai đoạn 1 (panel 1, xong trước): tokens, font, `Layout.jsx`, `Sidebar.jsx`,
`PageHeader.jsx`, `kiln-theme.css` (component chung), import `src/assets/pages/*.css`.

Giai đoạn 2 — 3 panel song song, phạm vi tách rời:

| Panel | Khu vực | Pages | Components | CSS riêng |
|---|---|---|---|---|
| p2 (codex) | Workspace + Setup | Overview, Members, TagsLabels, Models, Connectors, Evaluators, EvaluatorDetail, EvaluationSets, EvaluationSetDetail | AddEndpointDrawer, ModelDrawer, ModelSelect, AddEvaluatorModal, AddEvaluationSuiteModal, MemberModal, AddTagModal, TestEndpointModal, TestModelModal, QuickBrief | `src/assets/pages/setup.css` |
| p3 (claude) | Runs + Production | Datasets, DatasetDetail, UploadDataset, GoldenDataset, OfflineEval, RunDetail, JudgeCompare, OnlineEvalSetup, OnlineEval, OnlineEvalDetail | NewRunDrawer, NewRunModal, RowDetailModal, OfflineTraceDetail, RunHeatmap, GoldenItemModal, GoldenSuiteModal, StatusPill | `src/assets/pages/runs.css` |
| p4 (codex) | Data + Auth + Projects + Assistant | EvaluatorsBuilder, DataBuilder, EvalainEval, DataSources, Login, Register, VerifyEmail, ForgotPassword, ResetPassword, Projects, CreateProject | `databuilder/*`, AddDataSourceModal, `features/assistant/*`, Toaster, ConfirmDialog, DataState | `src/assets/pages/data.css` |

Luật:
1. Chỉ sửa file trong phạm vi của mình. **Không sửa** `design-system.css`, `index.css`,
   `kiln-theme.css`, `Layout.jsx`, `Sidebar.jsx`, `PageHeader.jsx`. Cần đổi component
   chung → ghi vào cuối report, panel 1 sẽ làm.
2. CSS riêng trang: viết vào file `src/assets/pages/<area>.css` của mình (đã import sẵn).
   Ưu tiên **xoá/đè** style cũ hardcode màu đỏ, radius 10/12px, shadow lạ, font-size lạ
   cho về tokens Kiln. Inline `style={{…}}` có màu/radius cũ cũng phải bỏ.
3. Mọi trang phải dùng `<PageHeader title subtitle description actions/>` chuẩn mới
   (không tự vẽ header). Nút chính dùng `.primary-button`, phụ `.secondary-button`.
4. Không đổi logic, API, route, text. Không thêm dependency.
5. Kiểm tra: `cd frontend && npm run build && npm test` phải pass. Dev server chạy sẵn
   ở `http://localhost:5175` để tự xem.
6. Xong: trả report ngắn gồm (a) file đã sửa, (b) việc còn tồn, (c) yêu cầu đổi component chung.

## 6. Công cụ kiểm tra hình ảnh

Dev server `http://localhost:5175` + backend `:8000` do panel 1 chạy sẵn. Mật khẩu chung
`KilnReview2026!`; **mỗi panel một tài khoản** (backend giới hạn 10 login/15 phút mỗi email):
`ui-p2@example.com`, `ui-p3@example.com`, `ui-p4@example.com`, panel 1 dùng `ui-review@example.com`.
Tất cả là Admin của mọi project; project mẫu: `travel`. Script cache phiên đăng nhập nên
chạy nhiều lần không tốn lượt login.

```bash
cd frontend
SHOOT_EMAIL=ui-<panel>@example.com SHOOT_SLUG=travel node _clone_assets/shoot.mjs <thư-mục-ảnh> [route ...]
# vd: SHOOT_SLUG=travel node _clone_assets/shoot.mjs /tmp/shots-p2 members setup/models setup/metrics
```
Route là path sau `/projects/travel` (`""` = overview) hoặc path tuyệt đối (`/login`, `/projects`).
Ảnh full-page 1440px → mở bằng tool đọc ảnh để tự đối chiếu với bảng ở mục 1–4.

## 7. Lưu ý cascade

Thứ tự nạp CSS (main.jsx): `index.css` (→ design-system.css, sidebar-collapse.css) →
`kiln-theme.css` → `pages/setup.css` → `pages/runs.css` → `pages/data.css`.
File khu vực nạp sau cùng nên rule cùng specificity sẽ thắng theme; đừng lạm dụng `!important`.

## 8. Ảnh Kiln thật để đối chiếu (chụp từ Kiln.app local, viewport 1700px)

Thư mục `/tmp/kiln-ref/`: `w-run.png` (form Run, nút Run xanh full-width), `w-dataset.png`
(bảng dataset, nút "Add Data" xám base-200, badge tag xám), `w-specs.png` (Evals: h1 + subtitle
đậm 16px + link "Read the Docs", nút "Create Eval" xanh, callout trắng viền + `.outline-button`,
bảng viền bo 8px), `w-models.png` (breadcrumb "Optimize ›", input/select h-48, badge pastel,
card grid), `w-prompts.png`, `w-settings.png` (settings rows), `w-generate.png`, `w-docs.png`.
Mở ảnh bằng tool đọc ảnh để so trực tiếp với trang của bạn.

Bổ sung component: `.outline-button` (viền đen 1px, nền trắng, h 32, 12px 600); `.secondary-button`
nay là nền `#f5f5f5` (DaisyUI btn mặc định), hover `#e7e5e4`.

## 9. Bổ sung sau vòng 2

- `PageHeader` có thêm prop `meta` (node) hiển thị cạnh tiêu đề — dùng cho StatusPill/badge.
- `textarea.ds-input` mặc định `min-height: 64px` (trước 96px).
- Assistant: giữ cửa sổ nổi kéo/thả (không dock, không chừa lề) — chỉ restyle theo Kiln.
