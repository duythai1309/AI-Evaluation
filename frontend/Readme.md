# Eval Platform — Frontend Clone (React)

Bản clone frontend của **Eval Platform** (`https://eval-documents.vercel.app`), dựng lại bằng
**React 18 + Vite + React Router**. Giao diện được tái hiện trung thực từ design-system CSS
gốc, cùng các tính năng tương tác (modal / drawer / menu).

## Chạy dự án

```bash
npm install
npm run dev      # http://localhost:5175
```

Mở `http://localhost:5175` → tự chuyển tới `/projects/greenfood-support`.

## Cấu trúc

```
src/
  main.jsx                     # entry, mount BrowserRouter
  App.jsx                      # bảng route (12 trang) + import fragment HTML
  styles/design-system.css     # CSS gốc (a+b+c.css gộp, sửa path font -> /media)
  components/
    Sidebar.jsx                # sidebar dựng lại thành React thật (NavLink + active state + drawer mobile)
    Layout.jsx                 # khung portal-shell (sidebar + main)
    RawPage.jsx                # render fragment HTML, chặn link nội bộ -> SPA nav, gắn overlay
    overlayController.js        # replay modal/drawer/menu đã capture, xử lý đóng (scrim/Esc/Cancel)
  pages/
    html/*.html                # nội dung <main> đã capture của từng trang
    overlays/*.html            # HTML overlay (drawer/modal/menu) + manifest.json
public/media/*.woff2           # font Geist gốc
scr/                           # screenshot: bản gốc + bản clone của cả 12 trang
```

## Các trang (routes)

| Route | Trang |
|-------|-------|
| `/projects/greenfood-support` | Workspace overview |
| `/projects/greenfood-support/members` | Members |
| `/projects/greenfood-support/settings/tags-labels` | Tags & Labels |
| `/projects/greenfood-support/setup/models` | LLM Models |
| `/projects/greenfood-support/setup/agents` | Connectors |
| `/projects/greenfood-support/setup/metrics` | Evaluators |
| `/projects/greenfood-support/setup/evaluators` | Evaluation Set |
| `/projects/greenfood-support/runs/datasets` | Datasets |
| `/projects/greenfood-support/runs` | Offline Eval |
| `/projects/greenfood-support/production/setup` | Online Eval Setup |
| `/projects/greenfood-support/production/evals` | Online Eval |

## Tính năng tương tác đã clone

- **Điều hướng SPA** + active state trên sidebar.
- **Modal**: Thêm model, Thêm thành viên, Thêm nhãn, Add evaluator, Tạo evaluation suite.
- **Drawer**: Add dataset, Add endpoint (trượt từ phải + scrim mờ).
- **Menu popover**: filter Tag trên trang Datasets.
- Đóng overlay bằng: click scrim/backdrop, nút Huỷ/Đóng, phím **Esc**.

## Ghi chú

Overlay được capture tĩnh từ app gốc, nên các nút submit (Lưu…) chỉ đóng overlay
(chưa nối backend). Đây là bản clone **giao diện + tương tác UI**, không bao gồm
API/dữ liệu thật của hệ thống gốc.
