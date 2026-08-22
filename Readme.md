# Eval Platform — Fullstack Clone (branch `test`)

Branch `test` gộp **cả frontend và backend**:

- **Frontend** — React 18 + Vite + React Router (thư mục `src/`, chi tiết bên dưới).
- **Backend** — Python + FastAPI (thư mục `backend/`, xem [backend/README.md](backend/README.md)).

## Chạy cả hai

```bash
# Frontend (terminal 1)
cd frontend
npm install
npm run dev                          # http://localhost:5175

# Backend (terminal 2, từ thư mục gốc)
python -m venv .venv && .venv\Scripts\activate
pip install -r backend/requirements.txt
uvicorn backend.app.main:app --port 8000 # API /api • Swagger UI /docs
```

CORS backend đã bật sẵn cho `localhost:5175`.

---

## Chạy qua Cloudflare Tunnel (public backend ra internet)

Dùng khi cần frontend đã deploy (Vercel) hoặc máy khác gọi được backend đang chạy ở
localhost — không cần mở port router.

### 1. Cài `cloudflared`

```powershell
winget install --id Cloudflare.cloudflared
# hoặc: choco install cloudflared
# mặc định cài vào C:\Program Files (x86)\cloudflared\cloudflared.exe
cloudflared --version
```

### 2. Bật backend trước

```powershell
uvicorn backend.app.main:app --port 8000
```

### 3. Mở quick tunnel trỏ vào backend

```powershell
cloudflared tunnel --url http://localhost:8000 --no-autoupdate
```

Log sẽ in ra URL công khai, dạng:

```
https://<ngau-nhien>.trycloudflare.com
```

> Quick tunnel **không cần tài khoản Cloudflare**, nhưng URL đổi mỗi lần chạy lại và
> không có cam kết uptime. Muốn URL cố định thì tạo *named tunnel*
> (`cloudflared tunnel login` → `cloudflared tunnel create <ten>` → `cloudflared tunnel route dns …`).

Chạy nền + ghi log (như setup hiện tại trong repo):

```powershell
Start-Process cloudflared -ArgumentList 'tunnel','--url','http://localhost:8000','--no-autoupdate' `
  -RedirectStandardOutput cloudflared.out.log -RedirectStandardError cloudflared.err.log -NoNewWindow
```

URL tunnel nằm trong `cloudflared.err.log` (cloudflared ghi log ra stderr).

### 4. Trỏ frontend sang URL tunnel

Sửa [frontend/.env](frontend/.env) — nhớ giữ hậu tố `/api`:

```env
VITE_API_BASE=https://<ngau-nhien>.trycloudflare.com/api
```

Rồi **restart** `npm run dev` (Vite chỉ đọc `.env` lúc khởi động).
Với bản deploy Vercel: khai lại biến này ở **Settings → Environment Variables** rồi redeploy.

### 5. CORS

`allow_origins` trong [backend/app/core/middleware.py](backend/app/core/middleware.py#L20) tính theo **origin của
trình duyệt**, không phải URL tunnel — nên `localhost:5175` và domain Vercel đã sẵn dùng được.
Chỉ khi phục vụ luôn frontend qua tunnel thì mới cần thêm domain `*.trycloudflare.com` vào danh sách đó.

### 6. Kiểm tra

```powershell
curl https://<ngau-nhien>.trycloudflare.com/api/health
# hoặc mở https://<ngau-nhien>.trycloudflare.com/docs
```

Dừng tunnel: `Ctrl+C`, hoặc `Stop-Process -Name cloudflared`.

---

## Frontend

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
frontend/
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
