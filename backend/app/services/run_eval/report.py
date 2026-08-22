"""Báo cáo run Offline Eval — dựng MỘT file HTML self-contained theo template VOTA_Evaluation.

Khung báo cáo (shell 1240px, 3 tab Overall/Logs/Insights, hero insight, KPI + dải phân
bố, rowList vấn đề, mScore theo tiêu chí, heatmap, bảng logs có filter + phân trang, và
một trang chi tiết cho mỗi trace định tuyến bằng hash `#detail/<id>`) lấy nguyên từ
`VOTA_Evaluation 1.html` — file đó là bản mẫu đã chốt với người đọc báo cáo.

Khác biệt so với bản mẫu, do dữ liệu offline eval không có:
- không có bucket/chủ đề → heatmap đổi trục thành metric × dải điểm (vẫn từ điểm thật);
- không có transcript nhiều lượt/tool call → phần "Hội thoại" là input ↔ output một lượt;
- không có sub-rubric → thẻ metric hiển thị reasoning của judge cho tiêu chí đó.
Không bịa thêm trục dữ liệu nào chỉ để lấp chỗ trống của template.

File không tham chiếu asset ngoài (CSS/JS inline) nên tải về máy vẫn mở đúng. Sản phẩm
xuất ra chỉ có HTML — không có nút lưu PDF và backend không kéo engine PDF nào
(weasyprint/chromium): thêm một engine là thêm một bản render khác đi phải bảo trì song
song. `@page` + `@media print` vẫn giữ để ai bấm Ctrl+P thì bản in mở sẵn mọi tab/hàng/
trang chi tiết đang bị ẩn thay vì ra bản cụt.
"""
from __future__ import annotations

import html
import re
import unicodedata
from datetime import datetime, timezone
from typing import Any, Iterable, Optional

from fastapi import HTTPException

from ...db import check_slug
from ...repositories import offline_eval as offlineEvalModel

PASS = 0.75
SEVERE = 0.50
LOGS_PAGE_SIZE = 10
# Cột "Trace" của bảng logs chỉ để nhận diện — nội dung đầy đủ nằm ở trang chi tiết.
# Việc cắt cho vừa 1 dòng do CSS (ellipsis theo bề rộng cột thật) lo; hằng số này chỉ
# để chuỗi khỏi phình HTML vô ích khi input dài hàng nghìn ký tự.
INPUT_PREVIEW_CHARS = 160

SEVERITY_LABELS = {
    "critical": "Nghiêm trọng",
    "warning": "Cần cải thiện",
    "context": "Bối cảnh quan trọng cho việc ra quyết định",
}
SEVERITY_TONES = {"critical": "fail", "warning": "warn", "context": "pass"}
STATUS_LABELS = {
    "done": "Hoàn tất", "failed": "Thất bại", "running": "Đang chạy", "queued": "Đang chờ",
}
# Số cột trace mỗi khối heatmap. 8 là số cột mà mã trace ("VOTA-ST-013") còn đọc được
# nguyên vẹn trên khổ A4 sau khi trừ cột tên metric — nhiều hơn thì header bị cắt cụt.
HEATMAP_CHUNK = 8
# Mã trace dài hơn thì cắt bớt; bản đầy đủ nằm ở tooltip của ô header.
HEATMAP_LABEL_CHARS = 12


# ---------------------------------------------------------------------------
# Helper format
# ---------------------------------------------------------------------------

def esc(value: Any) -> str:
    return html.escape("" if value is None else str(value))


def _num(value: Any) -> Optional[float]:
    """Cột NUMERIC của Postgres về dưới dạng Decimal — ép float trước mọi phép tính."""
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _fmt_score(value: Any, digits: int = 2) -> str:
    number = _num(value)
    return "—" if number is None else f"{number:.{digits}f}"


def _pct(value: Any) -> float:
    number = _num(value) or 0.0
    return max(0.0, min(100.0, number * 100))


def _fmt_dt(value: Any) -> str:
    """created_at của Postgres là UTC — đổi sang giờ máy chạy server để cùng một mốc
    thời gian với dòng "Xuất báo cáo", không lệch mấy tiếng so với nhau."""
    if not value:
        return "—"
    if isinstance(value, datetime):
        local = value.astimezone() if value.tzinfo else value
        return local.strftime("%d/%m/%Y %H:%M")
    return str(value)


def _slugify(text: str, limit: int = 60) -> str:
    """Tên file tải về — chỉ ASCII: Content-Disposition thuần không mang được dấu."""
    plain = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode()
    slug = re.sub(r"-+", "-", re.sub(r"[^a-zA-Z0-9]+", "-", plain)).strip("-").lower()
    return slug[:limit].strip("-") or "run"


def _flat(text: Any) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def _truncate(text: Any, limit: int) -> str:
    flat = _flat(text)
    return flat if len(flat) <= limit else flat[:limit].rstrip() + "…"


def _tone_of(value: Optional[float]) -> str:
    """pass/warn/fail — cùng ngưỡng với UI: ≥0.75 đạt, <0.50 nghiêm trọng."""
    if value is None:
        return "warn"
    if value >= PASS:
        return "pass"
    return "fail" if value < SEVERE else "warn"


def _sem(tone: str) -> dict[str, str]:
    return {
        "fg": f"var(--sem-{tone})",
        "fill": f"var(--sem-{tone}-fill)",
        "soft": f"var(--sem-{tone}-soft)",
        "border": f"var(--sem-{tone}-border)",
    }


def _pill_style(tone: str) -> str:
    s = _sem(tone)
    return f'color:{s["fg"]};background:{s["soft"]};border-color:{s["border"]}'


# ---------------------------------------------------------------------------
# Thống kê — bám đúng quy tắc của trang Run detail
# ---------------------------------------------------------------------------

def _scores_of(row: dict[str, Any]) -> list[float]:
    return [v for v in (_num(x) for x in (row.get("criteria_scores") or {}).values()) if v is not None]


def _passes_all(row: dict[str, Any]) -> bool:
    """All-pass rule: MỌI evaluator phải ≥ ngưỡng, điểm trung bình cao không bù được."""
    if row.get("verdict") == "error" or row.get("score") is None:
        return False
    scores = _scores_of(row)
    return all(s >= PASS for s in scores) if scores else row.get("verdict") == "pass"


def _has_error_cell(row: dict[str, Any]) -> bool:
    """Ô null do timeout/rớt kết nối lúc gọi judge — cùng định nghĩa với nút
    "Chạy lại N ô lỗi" trên UI, để hai con số nói về cùng một thứ thì bằng nhau."""
    return any(v is None for v in (row.get("criteria_scores") or {}).values())


def _row_verdict(row: dict[str, Any]) -> str:
    """3 mức như bản mẫu: pass (đạt) · warn (không đạt) · fail (cần ưu tiên)."""
    if _has_error_cell(row) or row.get("score") is None or row.get("verdict") == "error":
        return "fail"
    if _passes_all(row):
        return "pass"
    return "fail" if any(s < SEVERE for s in _scores_of(row)) else "warn"


VERDICT_LABELS = {"pass": "Đạt", "warn": "Không đạt", "fail": "Ưu tiên"}


def _top_issue(row: dict[str, Any]) -> str:
    """Tiêu chí kéo trace xuống — cột 'Top issue' của bảng logs bản mẫu."""
    if _has_error_cell(row):
        missing = [k for k, v in (row.get("criteria_scores") or {}).items() if v is None]
        return f"Lỗi chấm: {missing[0]}" if missing else "Lỗi chấm"
    scored = [(k, _num(v)) for k, v in (row.get("criteria_scores") or {}).items()]
    scored = [(k, v) for k, v in scored if v is not None]
    if not scored:
        return "—"
    key, value = min(scored, key=lambda item: item[1])
    return key if value < PASS else "—"


def compute_stats(results: list[dict[str, Any]]) -> dict[str, Any]:
    """Số liệu Overall + bảng điểm theo tiêu chí, tính lại từ chính results của run."""
    total = len(results)
    verdicts = {row_index: _row_verdict(row) for row_index, row in enumerate(results)}
    counts = {
        tone: sum(1 for value in verdicts.values() if value == tone)
        for tone in ("pass", "warn", "fail")
    }
    severe = [row for row in results if any(s < SEVERE for s in _scores_of(row))]
    errored = [row for row in results if _has_error_cell(row)]

    metrics: dict[str, dict[str, Any]] = {}
    for row in results:
        for key, raw in (row.get("criteria_scores") or {}).items():
            value = _num(raw)
            metric = metrics.setdefault(
                key, {"key": key, "total": 0.0, "count": 0, "pass": 0, "severe": 0, "na": 0}
            )
            if value is None:
                metric["na"] += 1
                continue
            metric["total"] += value
            metric["count"] += 1
            metric["pass"] += 1 if value >= PASS else 0
            metric["severe"] += 1 if value < SEVERE else 0
    metric_stats = sorted(
        ({**m, "avg": m["total"] / m["count"]} for m in metrics.values() if m["count"]),
        key=lambda m: m["avg"],
    )

    scored = [s for s in (_num(row.get("score")) for row in results) if s is not None]
    return {
        "total": total,
        "pass_count": counts["pass"],
        "warn_count": counts["warn"],
        "fail_count": counts["fail"],
        "not_passed_count": total - counts["pass"],
        "severe_count": len(severe),
        "error_count": len(errored),
        "pass_pct": round(counts["pass"] * 100 / total) if total else 0,
        "avg_score": round(sum(scored) / len(scored), 4) if scored else None,
        "metric_stats": metric_stats,
        "below_threshold_metrics": sum(1 for m in metric_stats if m["avg"] < PASS),
    }


def _trace_anchor(row: dict[str, Any]) -> str:
    return f"trace-{int(row.get('index') or 0) + 1}"


def _trace_label(row: dict[str, Any]) -> str:
    return str(row.get("row_id") or f"Trace #{int(row.get('index') or 0) + 1}")


def _rows_by_trace_id(results: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Insight tham chiếu trace bằng row_id HOẶC 'trace-N' — nhận cả hai như FE."""
    index: dict[str, dict[str, Any]] = {}
    for row in results:
        index[_trace_anchor(row)] = row
        if row.get("row_id"):
            index[str(row["row_id"])] = row
    return index


# ---------------------------------------------------------------------------
# CSS — lấy từ template VOTA, bỏ rule của thành phần không dùng, thêm khối in
# ---------------------------------------------------------------------------

REPORT_CSS = """
:root {
  --background:#ffffff; --card:#ffffff; --foreground:#252525;
  --muted:#f7f7f7; --muted-foreground:#8c8c8c;
  --hairline:#e8e8e8; --border:#e8e8e8;
  --radius-sm:8px; --radius-md:10px; --radius-lg:12px;
  --font-sans: "Geist Sans","Inter",ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif;
  --font-mono: "Geist Mono",ui-monospace,SFMono-Regular,Menlo,monospace;
  --primary:#e7000b;
  --sem-pass:#15803d; --sem-pass-fill:#22c55e; --sem-pass-soft:#f0fdf4; --sem-pass-border:#86efac;
  --sem-warn:#b45309; --sem-warn-fill:#f59e0b; --sem-warn-soft:#fffbeb; --sem-warn-border:#fde68a;
  --sem-fail:#b91c1c; --sem-fail-fill:#ef4444; --sem-fail-soft:#fef2f2; --sem-fail-border:#fca5a5;
}
@media (prefers-color-scheme: dark) {
  :root {
    --background:#101012; --card:#18181b; --foreground:#ededed;
    --muted:#202024; --muted-foreground:#9a9aa1;
    --hairline:#2c2c30; --border:#2c2c30;
    --sem-pass:#4ade80; --sem-pass-soft:rgba(34,197,94,0.14); --sem-pass-border:rgba(34,197,94,0.45);
    --sem-warn:#fbbf24; --sem-warn-soft:rgba(245,158,11,0.14); --sem-warn-border:rgba(245,158,11,0.45);
    --sem-fail:#f87171; --sem-fail-soft:rgba(239,68,68,0.14); --sem-fail-border:rgba(239,68,68,0.45);
  }
}
* { box-sizing: border-box; }
/* Nested grid/flex mặc định min-width:auto — chuỗi dài không có khoảng trắng (row_id,
   JSON) sẽ đẩy vỡ shell 1240px và làm cả trang cuộn ngang. Reset về 0 để chữ tự xuống
   dòng; heatmap và bảng logs tự khai min-width riêng và thắng nhờ thứ tự nguồn. */
.dash, .dash * { min-width: 0; }
.dash p, .dash span, .dash div, .dash code, .dash td, .dash th { overflow-wrap: break-word; word-break: break-word; }
html, body {
  display:block; width:100%; margin:0; padding:0;
  background:var(--background); color:var(--foreground);
  font-family: var(--font-sans); -webkit-font-smoothing:antialiased;
}
/* "Grid center": 2 rãnh ngoài 1fr bằng nhau, rãnh giữa cap 1240px — canh giữa xác
   định ngay từ đầu tài liệu, không phụ thuộc margin:auto. */
.pageShell { display:grid; grid-template-columns: minmax(16px,1fr) minmax(0,1240px) minmax(16px,1fr); width:100%; }
.pageShell > * { grid-column: 2; min-width:0; }
.pageShell[hidden] { display:none; }
:focus-visible { outline:2px solid var(--sem-pass-fill); outline-offset:2px; }

.topHeader { border-bottom:1px solid var(--hairline); padding:20px 24px; }
.topHeaderInner { display:flex; align-items:flex-start; justify-content:space-between; gap:16px; flex-wrap:wrap; }
.crumb { color:var(--muted-foreground); font-size:12px; font-weight:650; letter-spacing:0.04em; text-transform:uppercase; margin-bottom:6px; }
.pageTitle { margin:0 0 6px; font-size:22px; font-weight:680; letter-spacing:-0.015em; }
.pageSub { margin:0; color:var(--muted-foreground); font-size:13px; }

.dash { padding:24px 24px 60px; }
.detailSummaryBar { display:flex; flex-wrap:wrap; gap:14px 28px; align-items:center; margin:0 0 20px; padding:14px 18px; border:1px solid var(--hairline); border-radius:12px; background:var(--card); }
.detailSummaryItem { display:flex; flex-direction:column; gap:4px; min-width:0; }
.detailSummaryLabel { font-size:11px; color:var(--muted-foreground); text-transform:uppercase; letter-spacing:0.04em; }
.detailSummaryValue { font-size:13.5px; font-weight:650; }

/* tabs */
.evalRunTabs { display:grid; gap:18px; }
.evalRunTabList { display:inline-flex; width:fit-content; align-items:center; gap:6px; border:1px solid var(--border); border-radius:var(--radius-md); background:var(--muted); padding:4px; }
.evalRunTab, .evalRunTabActive { display:inline-flex; min-height:36px; align-items:center; gap:8px; border:1px solid transparent; border-radius:var(--radius-sm); background:transparent; padding:0 12px; color:var(--muted-foreground); font:inherit; font-size:14px; font-weight:700; cursor:pointer; }
.evalRunTab svg, .evalRunTabActive svg { flex-shrink:0; }
.evalRunTab b, .evalRunTabActive b { font-size:13px; font-weight:800; }
.evalRunTab:hover { color:var(--foreground); }
.evalRunTabActive { border-color:var(--hairline); background:var(--card); color:var(--foreground); }
[role="tabpanel"] { display:grid; gap:24px; min-width:0; }
[role="tabpanel"][hidden] { display:none; }

/* hero */
.insight { display:grid; grid-template-columns:minmax(0,1.7fr) minmax(228px,0.82fr); gap:28px;
  border:1px solid var(--hairline); border-left:4px solid var(--accent, var(--border));
  border-radius:var(--radius-md); background:var(--card); padding:22px 26px; }
@media (max-width:860px){ .insight{ grid-template-columns:1fr; gap:18px; } }
.insightBody { display:grid; gap:13px; align-content:start; min-width:0; }
.insightEyebrow { display:inline-flex; align-items:center; gap:6px; color:var(--muted-foreground); font-size:11px; font-weight:680; letter-spacing:0.06em; text-transform:uppercase; }
.insightHeadRow { display:flex; align-items:center; gap:12px; flex-wrap:wrap; }
.insightHeadline { margin:0; font-size:20px; font-weight:680; line-height:27px; letter-spacing:-0.015em; }
.insightNarrative { margin:0; color:var(--muted-foreground); font-size:13.5px; line-height:22px; }
.insightChips { display:flex; flex-wrap:wrap; align-items:center; gap:6px 16px; }
.insightChip { display:inline-flex; align-items:center; gap:5px; color:var(--muted-foreground); font-size:12.5px; font-weight:500; }
.insightChip strong { color:var(--foreground); font-weight:680; }
.insightScore { display:grid; align-content:center; gap:7px; border-left:1px solid var(--hairline); padding-left:28px; }
@media (max-width:860px){ .insightScore{ border-left:0; padding-left:0; } }
.insightScoreNum { font-size:52px; font-weight:720; line-height:1; letter-spacing:-0.03em; }
.insightScoreLabel { color:var(--muted-foreground); font-size:12px; font-weight:650; letter-spacing:0.03em; text-transform:uppercase; }
.insightMeter { position:relative; height:7px; margin-top:4px; border-radius:999px; background:var(--muted); overflow:hidden; }
.insightMeterFill { position:absolute; inset:0 auto 0 0; border-radius:999px; }
.insightMeterCap { color:var(--muted-foreground); font-size:11.5px; font-weight:500; }

.verdict { display:inline-flex; align-items:center; gap:6px; min-height:28px; border:1px solid; border-radius:999px; padding:0 12px; font-size:13px; font-weight:700; white-space:nowrap; }
.verdict::before { content:""; width:7px; height:7px; border-radius:999px; background:currentColor; }
.verdictBig { min-height:30px; padding:0 13px; font-size:14px; }

/* generic panel */
.panel { border:1px solid var(--hairline); border-radius:var(--radius-md); background:var(--card); padding:20px; }
.panelHead { display:flex; align-items:center; justify-content:space-between; gap:12px; flex-wrap:wrap; margin:0 0 14px; }
.panelHeadTitle { margin:0; font-size:14px; font-weight:650; letter-spacing:-0.01em; }
.panelHeadHint { margin:2px 0 0; color:var(--muted-foreground); font-size:12px; font-weight:500; }
.countChip { display:inline-flex; min-width:20px; height:18px; align-items:center; justify-content:center; margin-left:4px; border-radius:999px; background:var(--muted); color:var(--muted-foreground); padding:0 6px; font-size:11px; font-weight:680; vertical-align:1px; }
.emptyNote { margin:0; color:var(--muted-foreground); font-size:13px; }

/* KPI */
.kpiGrid { display:grid; grid-template-columns:repeat(3, minmax(0,1fr)); gap:12px; }
@media (max-width:900px){ .kpiGrid{ grid-template-columns:repeat(2, minmax(0,1fr)); } }
@media (max-width:560px){ .kpiGrid{ grid-template-columns:1fr; } }
.kpiCard { display:grid; gap:5px; align-content:start; border:1px solid var(--hairline); border-radius:var(--radius-md); background:var(--card); padding:15px 16px 14px; }
.kpiCardLabel { display:inline-flex; align-items:center; gap:7px; color:var(--muted-foreground); font-size:11px; font-weight:650; letter-spacing:0.04em; text-transform:uppercase; }
.kpiDot { width:7px; height:7px; flex:none; border-radius:999px; }
.kpiCardValue { font-size:30px; font-weight:700; line-height:38px; letter-spacing:-0.02em; }
.kpiCardSub { color:var(--muted-foreground); font-size:12px; font-weight:500; }

/* distribution */
.distWrap { display:grid; gap:9px; margin-top:16px; padding-top:16px; border-top:1px solid var(--hairline); }
.distBar { display:flex; height:12px; border-radius:999px; overflow:hidden; background:var(--muted); }
.distSeg { height:100%; }
.distSeg + .distSeg { box-shadow:-1px 0 0 var(--card); }
.distLegend { display:flex; flex-wrap:wrap; gap:6px 18px; }
.legItem { display:inline-flex; align-items:center; gap:7px; font-size:12px; color:var(--muted-foreground); font-weight:500; }
.legItem strong { color:var(--foreground); font-weight:700; }
.legDot { width:9px; height:9px; border-radius:3px; }

/* rows (issues) */
.rowList { display:grid; gap:8px; }
.row { position:relative; border:1px solid var(--hairline); border-radius:var(--radius-lg); background:var(--card); overflow:hidden; }
.row.rowOpen { border-color:#c7c7c7; }
.rowHead { display:grid; grid-template-columns:24px minmax(0,1fr) auto; align-items:center; gap:12px; width:100%; border:0; background:transparent; padding:12px 14px; text-align:left; cursor:pointer; font:inherit; color:inherit; }
.rowRank { display:inline-flex; width:22px; height:22px; align-items:center; justify-content:center; border-radius:999px; border:1px solid transparent; color:#fff; font-size:11px; font-weight:700; }
.rowMain { display:flex; align-items:center; flex-wrap:wrap; gap:6px 10px; min-width:0; }
.rowTitle { font-size:13px; font-weight:650; line-height:18px; letter-spacing:-0.01em; }
.rowRight { display:inline-flex; align-items:center; gap:8px; white-space:nowrap; }
.rowPct { font-size:12px; font-weight:650; min-width:32px; text-align:right; }
.rowChevron { color:var(--muted-foreground); transition:transform 180ms cubic-bezier(0.32,0.72,0,1); }
.row.rowOpen .rowChevron { transform:rotate(180deg); }
.rowDetail { display:grid; gap:10px; padding:2px 16px 14px 50px; }
.rowDetail[hidden] { display:none; }
.rowDetail p { margin:0; color:var(--muted-foreground); font-size:13px; line-height:20px; }

.issueMeta { display:flex; flex-wrap:wrap; align-items:center; gap:7px 9px; margin-bottom:2px; }
.causePill { display:inline-flex; align-items:center; min-height:22px; border:1px solid; border-radius:var(--radius-sm); padding:0 8px; font-size:11px; font-weight:650; white-space:nowrap; }
.metricChip { display:inline-flex; align-items:center; min-height:20px; border:1px solid var(--hairline); border-radius:var(--radius-sm); background:var(--card); color:var(--muted-foreground); padding:0 7px; font-family:var(--font-mono); font-size:11px; font-weight:500; }
.issueDistRow { display:flex; align-items:baseline; gap:10px; flex-wrap:wrap; margin:6px 0; }
.distChips { display:flex; flex-wrap:wrap; gap:6px; }
.distChip { display:inline-flex; align-items:center; border:1px solid; border-radius:999px; padding:2px 9px; font-size:11px; font-weight:650; white-space:nowrap; }
.caseChipGrid { display:flex; flex-wrap:wrap; gap:6px; margin:6px 0 4px; }
.caseChip { display:inline-flex; align-items:center; border:1px solid var(--hairline); border-radius:999px; background:var(--card); color:var(--primary); padding:3px 10px; font-family:var(--font-mono); font-size:11px; font-weight:650; white-space:nowrap; text-decoration:none; }
.caseChip:hover { background:var(--primary); color:#fff; border-color:var(--primary); }
.findingImpactBtn { display:inline-flex; align-items:center; gap:4px; border:none; background:none; padding:0; cursor:pointer; font:inherit; color:var(--muted-foreground); font-size:12px; font-weight:600; }
.findingImpactBtn:hover { color:var(--primary); }
.findingCaseList[hidden] { display:none; }
.issueBody { display:grid; gap:10px; margin-top:4px; }
.blockLabel { display:inline-flex; align-items:center; gap:6px; color:var(--muted-foreground); font-size:10px; font-weight:680; letter-spacing:0.06em; text-transform:uppercase; }
.subFinding { display:grid; gap:8px; border:1px solid var(--hairline); border-radius:var(--radius-md); background:var(--card); padding:12px 14px; }
.subFindingTitle { margin:0; display:flex; align-items:flex-start; gap:9px; font-size:13px; font-weight:650; line-height:19px; }
.subFindingIdx { flex-shrink:0; display:inline-flex; width:18px; height:18px; align-items:center; justify-content:center; border-radius:999px; color:#fff; font-size:10px; font-weight:700; margin-top:1px; }
.fix { display:grid; gap:7px; margin-top:13px; border:1px solid var(--hairline); border-left:3px solid var(--border); border-radius:var(--radius-md); background:var(--muted); padding:12px 14px; }
.fixLabel { display:inline-flex; align-items:center; gap:6px; font-size:10px; font-weight:680; letter-spacing:0.06em; text-transform:uppercase; }
.fixDesc { margin:0; color:var(--muted-foreground); font-size:13px; line-height:20px; }

/* metric bars (Overall) */
.metricGrid { display:grid; grid-template-columns:repeat(2, minmax(0,1fr)); gap:10px 28px; }
@media (max-width:760px){ .metricGrid{ grid-template-columns:1fr; } }
.mScore { display:grid; gap:9px; padding:15px 0; border-bottom:1px solid var(--hairline); }
.mScoreTop { display:grid; grid-template-columns:minmax(0,1fr) minmax(80px,120px) 56px; align-items:center; gap:16px; }
@media (max-width:920px){ .mScoreTop{ grid-template-columns:minmax(0,1fr) minmax(64px,96px) 50px; gap:12px; } }
.mScoreName { display:flex; align-items:baseline; gap:6px; min-width:0; }
.mScoreName code { font-family:var(--font-mono); font-size:13px; font-weight:650; color:var(--foreground); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.mScoreTrack { position:relative; height:8px; border-radius:999px; background:var(--muted); overflow:visible; }
.mScoreFill { position:absolute; left:0; top:0; bottom:0; border-radius:999px; }
.mScoreThresh { position:absolute; top:-3px; bottom:-3px; width:2px; border-radius:2px; background:color-mix(in srgb, var(--foreground) 38%, transparent); }
.mScoreNum { font-family:var(--font-mono); font-size:14px; font-weight:700; text-align:right; }
.mScoreDesc { margin:0; color:var(--muted-foreground); font-size:12px; line-height:17px; }

/* heatmap */
.heatBlock[hidden] { display:none; }
/* Trên màn hình mỗi lúc chỉ có 1 khối nên không cần vách ngăn; bản in mở hết
   thì các khối phải tách nhau ra cho khỏi dính thành một khối liền. */
@media print { .heatBlock + .heatBlock { margin-top:14px; padding-top:12px; border-top:1px solid var(--hairline); } }
.heatChunkLabel { margin:0 0 8px; color:var(--muted-foreground); font-size:11px; font-weight:650; letter-spacing:0.04em; text-transform:uppercase; }
.heatScroll { overflow-x:auto; margin:0 -4px; padding:0 4px; }
.heat { width:100%; border-collapse:collapse; table-layout:fixed; }
.heat th { background:var(--muted); color:var(--muted-foreground); font-size:9.5px; font-weight:650; text-align:center; padding:9px 3px; white-space:nowrap; border-bottom:1px solid var(--border); font-family:var(--font-mono); overflow:hidden; text-overflow:ellipsis; }
.heat th a { color:inherit; text-decoration:none; }
.heat th a:hover { color:var(--primary); text-decoration:underline; }
/* Cột tên metric giữ nguyên bề rộng; các cột trace chia đều phần còn lại */
.heat th.heatLeft, .heat td.heatLeft { text-align:left; white-space:nowrap; width:18%; min-width:140px; }
.heat td { padding:0; border-bottom:1px solid var(--hairline); text-align:center; }
.heat th.heatFiller, .heat td.heatFiller { background:transparent; border-bottom-color:transparent; }
.heat tbody tr:last-child td { border-bottom:0; }
.heatTopic { padding:10px 14px 10px 0; font-size:12px; }
.heatTopic strong { display:block; font-weight:650; color:var(--foreground); white-space:nowrap; }
.heatTopic span { color:var(--muted-foreground); font-size:10px; font-weight:500; }
.heatCell { display:block; margin:3px; border-radius:var(--radius-sm); padding:8px 2px; font-family:var(--font-mono); font-size:11px; font-weight:650; }
.heatCellNa { color:var(--muted-foreground); background:var(--muted); }
.heatLegend { display:flex; align-items:center; gap:9px; margin-top:14px; color:var(--muted-foreground); font-size:11px; font-weight:600; flex-wrap:wrap; }
.heatLegendBar { height:8px; width:132px; border-radius:999px; background:linear-gradient(90deg, color-mix(in srgb, var(--sem-fail-fill) 55%, var(--card)), var(--card) 50%, color-mix(in srgb, var(--sem-pass-fill) 50%, var(--card))); border:1px solid var(--hairline); }
.spacer { flex:1; }

/* Logs */
.workspacePanel { position:relative; border:1px solid var(--hairline); border-radius:var(--radius-md); background:var(--card); padding:20px; }
.panelToolbar { display:flex; align-items:flex-end; justify-content:space-between; gap:16px; margin-bottom:14px; }
.panelToolbar h3 { margin:0; font-size:16px; font-weight:650; line-height:24px; }
.panelToolbar p { margin:4px 0 0; color:var(--muted-foreground); font-size:12px; }
.logsFilterRow { display:flex; align-items:center; gap:8px; flex-wrap:wrap; margin-bottom:14px; }
.filterGroup { display:flex; align-items:center; gap:8px; flex-wrap:wrap; }
.fBadge { display:inline-flex; height:28px; align-items:center; border:1px solid var(--border); border-radius:999px; background:var(--muted); color:var(--foreground); padding:0 11px; font:inherit; font-size:12px; font-weight:650; cursor:pointer; }
.fBadgeActive { border-color:var(--primary); background:var(--primary); color:#fff; }
.logsShowing { margin-left:auto; color:var(--muted-foreground); font-size:12px; }
.dsTableFrame { overflow-x:auto; border:1px solid var(--border); border-radius:var(--radius-lg); background:var(--card); }
/* table-layout:fixed là BẮT BUỘC cùng với .table-cell-helper{nowrap}: ở chế độ auto,
   bảng nới cột Trace ra vừa cả câu input không xuống dòng và đẩy vỡ bố cục. */
.dsDataTable { width:100%; min-width:820px; border-collapse:collapse; table-layout:fixed; }
.dsDataTable th, .dsDataTable td { padding:9px 12px; vertical-align:middle; text-align:left; border-bottom:1px solid var(--hairline); }
.dsDataTable th { background:var(--muted); color:var(--foreground); font-size:12px; font-weight:650; }
.dsDataTable td { font-size:13px; }
/* Header cột số hẹp — để tự xuống dòng thì "Golden" bị cắt thành "Golde/n" */
.dsDataTable th.colNum { white-space:nowrap; }
.traceRow { cursor:pointer; }
.traceRow:hover { background:var(--muted); }
.mono-cell { color:var(--muted-foreground); font-family:var(--font-mono); font-size:12px; }
/* Preview input phải gọn đúng 1 dòng, cắt bằng ellipsis theo bề rộng cột thật —
   cắt theo SỐ KÝ TỰ thì cột hẹp lại (bản in A4) là chữ tràn xuống dòng thứ hai,
   làm mỗi hàng cao gấp rưỡi. Nội dung đầy đủ nằm ở tooltip và trang chi tiết. */
.table-cell-helper { margin:2px 0 0; color:var(--muted-foreground); font-size:11px;
  white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
/* "Không đạt" / "instruction-following" bị bẻ xuống 2 dòng làm cao gấp đôi cả hàng
   trong khi cột thừa chỗ — giữ nguyên một dòng, chỉ cột Trace mới được xuống dòng. */
.verdictText { font-weight:700; font-size:12.5px; white-space:nowrap; }
.dsDataTable td.colNum, .dsDataTable td.topIssue { white-space:nowrap; }
.scoreCell { display:inline-flex; align-items:center; gap:8px; min-width:0; width:100%; }
.scoreCellTrack { position:relative; flex:1 1 auto; min-width:48px; height:6px; border-radius:var(--radius-sm); background:var(--muted); overflow:hidden; }
.scoreCellFill { display:block; height:100%; border-radius:var(--radius-sm); }
.scoreCellValue { flex:0 0 auto; font-family:var(--font-mono); font-size:12px; font-weight:650; }
.catalogPagination { display:flex; align-items:center; gap:10px; padding:12px 4px 0; }
.catalogPageBtn { display:inline-flex; align-items:center; justify-content:center; width:28px; height:28px; border:1px solid var(--border); border-radius:6px; background:var(--background); color:var(--foreground); cursor:pointer; }
.catalogPageBtn:disabled { opacity:0.4; cursor:not-allowed; }
.catalogPageInfo { font-size:12px; color:var(--foreground); flex:1; text-align:center; }

/* Insights */
.detailSectionLabel { margin:0 0 8px; font-size:10.5px; font-weight:700; letter-spacing:0.05em; text-transform:uppercase; color:var(--muted-foreground); }
.insightsIntro { margin:0 0 20px; color:var(--muted-foreground); font-size:13.5px; line-height:22px; }
.findingsList { display:grid; gap:16px; }
.findingCard { border:1px solid var(--hairline); border-left:4px solid var(--border); border-radius:var(--radius-md); background:var(--card); padding:18px 20px; }
.findingTop { display:flex; align-items:center; gap:10px; margin-bottom:10px; flex-wrap:wrap; }
.findingIdx { display:inline-flex; width:22px; height:22px; align-items:center; justify-content:center; border-radius:999px; color:#fff; font-size:11px; font-weight:700; flex-shrink:0; }
.findingSeverity { display:inline-flex; align-items:center; min-height:22px; border:1px solid; border-radius:999px; padding:0 10px; font-size:11px; font-weight:650; }
.findingHeadline { margin:0 0 10px; font-size:15px; font-weight:680; line-height:22px; letter-spacing:-0.01em; }
.findingMetricNote { display:flex; align-items:center; flex-wrap:wrap; gap:6px; margin:-4px 0 10px; }
.findingMetricNoteLabel { color:var(--muted-foreground); font-size:10px; font-weight:680; letter-spacing:0.04em; text-transform:uppercase; }
.findingBody { margin:0; font-size:13.5px; line-height:22px; color:var(--foreground); }
.findingEvidence { margin:10px 0 0; padding:8px 11px; background:var(--muted); border-left:3px solid var(--muted-foreground); border-radius:0 6px 6px 0; font-size:12.5px; font-style:italic; line-height:19px; }
.findingReco { display:grid; gap:4px; margin-top:14px; padding:12px 14px; border-radius:var(--radius-md); background:var(--muted); }
.findingRecoLabel { font-size:10px; font-weight:700; letter-spacing:0.06em; text-transform:uppercase; color:var(--muted-foreground); }
.findingRecoText { margin:0; font-size:13px; line-height:20px; color:var(--foreground); }

/* Trang chi tiết trace */
.backLink { color:inherit; text-decoration:none; display:inline-flex; align-items:center; gap:6px; }
.backLink:hover { text-decoration:underline; }
.traceDetailInner { display:grid; gap:10px; padding:12px 0; }
.traceDetailId { margin:0; font-family:var(--font-mono); font-size:11px; color:var(--muted-foreground); }
.traceDetailGrid { display:grid; grid-template-columns:minmax(0,1fr) minmax(0,1.15fr); gap:20px; align-items:start; }
@media (max-width:900px){ .traceDetailGrid{ grid-template-columns:1fr; } }
.traceDetailLeft, .traceDetailRight { min-width:0; border:1px solid var(--hairline); border-radius:12px; padding:16px; background:var(--card); }
.transcript { display:grid; gap:10px; align-content:start; }
.turnBubble { display:grid; gap:4px; max-width:88%; }
.turnBubble.turnUser { justify-self:end; justify-items:end; }
.turnBubble.turnAssistant { justify-self:start; justify-items:start; }
.turnRole { font-size:9.5px; font-weight:700; letter-spacing:0.05em; text-transform:uppercase; color:var(--muted-foreground); padding:0 2px; }
.turnContent { border-radius:var(--radius-lg); padding:9px 12px; font-size:12.5px; line-height:19px; white-space:pre-wrap; word-break:break-word; }
.turnUser .turnContent { background:#000; color:#fff; border-bottom-right-radius:4px; }
.turnAssistant .turnContent { background:var(--card); border:1px solid var(--hairline); border-bottom-left-radius:4px; }
.turnExpected .turnContent { background:var(--sem-pass-soft); border:1px solid var(--sem-pass-border); }
.metricCardLog { border:1px solid var(--hairline); border-left:3px solid var(--border); border-radius:var(--radius-sm); background:var(--card); padding:10px 12px; }
.metricCardLog + .metricCardLog { margin-top:8px; }
.metricCardNa { opacity:0.7; }
.metricCardTop { display:flex; align-items:center; gap:8px; flex-wrap:wrap; margin-bottom:6px; }
.metricCardTop b { font-size:13px; }
.metricCardKey { font-family:var(--font-mono); font-size:10px; color:var(--muted-foreground); }
.metricCardScore { font-family:var(--font-mono); font-size:12px; font-weight:700; border:1px solid; border-radius:999px; padding:1px 8px; }
.naTag { font-size:11px; color:var(--muted-foreground); background:var(--muted); border-radius:999px; padding:1px 7px; }
.metricCardReasonP { margin:6px 0 0; font-size:12.5px; line-height:19px; white-space:pre-wrap; }
.boGroupLabel { font-size:11px; font-weight:700; letter-spacing:0.04em; text-transform:uppercase; margin:14px 0 6px; color:var(--muted-foreground); }
.boGroupLabel:first-child { margin-top:0; }
.reportFoot { margin-top:26px; padding-top:14px; border-top:1px solid var(--hairline); color:var(--muted-foreground); font-size:12px; }

/* --- Bản in / PDF -------------------------------------------------------
   Trên màn hình báo cáo là dashboard: chỉ 1 tab mở, hàng vấn đề gập lại, logs
   phân trang, trang chi tiết ẩn sau hash. Bản in KHÔNG có ai bấm được, nên mọi
   thứ đang ẩn phải mở hết — nếu không, PDF sẽ chỉ có đúng tab Overall. */
@page { size:A4; margin:12mm 10mm; }
@media print {
  :root {
    --background:#fff; --card:#fff; --foreground:#252525; --muted:#f7f7f7;
    --muted-foreground:#6b6b72; --hairline:#e0e0e0; --border:#e0e0e0;
    --sem-pass:#15803d; --sem-pass-soft:#f0fdf4; --sem-pass-border:#86efac;
    --sem-warn:#b45309; --sem-warn-soft:#fffbeb; --sem-warn-border:#fde68a;
    --sem-fail:#b91c1c; --sem-fail-soft:#fef2f2; --sem-fail-border:#fca5a5;
  }
  /* Nền của pill/tile là thông tin (đạt/không đạt), không phải trang trí */
  * { -webkit-print-color-adjust:exact; print-color-adjust:exact; }
  body { font-size:10.5px; }
  .pageShell { grid-template-columns:0 minmax(0,1fr) 0; }
  .topHeader, .dash { padding-left:0; padding-right:0; }
  .dash { padding-bottom:0; }
  .evalRunTabList, .logsFilterRow, .catalogPagination,
  .rowChevron, .noPrint { display:none !important; }
  /* Mở mọi thứ đang bị ẩn: tab, hàng vấn đề, danh sách case, trang chi tiết */
  [role="tabpanel"][hidden] { display:grid !important; }
  .rowDetail[hidden], .findingCaseList[hidden] { display:grid !important; }
  .heatBlock[hidden] { display:block !important; }
  #mainDashView[hidden], #detailView[hidden], .detailPage[hidden] { display:grid !important; }
  .traceGroup { display:table-row-group !important; }
  /* Chỉ khối NHỎ mới cấm cắt. Cấm cắt cả panel/insight thì một panel không vừa chỗ
     còn lại sẽ nhảy nguyên sang trang sau, để lại nửa trang trắng. */
  .kpiCard, .row, .subFinding, .metricCardLog, .turnBubble, .mScore,
  .findingReco, .fix { break-inside:avoid; }
  .panelHead, .panelToolbar, .findingTop, .insightHeadRow { break-after:avoid; }
  /* Bề ngang A4 lọt dưới breakpoint 860px nên hero bị xếp dọc, đẩy đồng hồ tỷ lệ đạt
     xuống dưới và bỏ trống nửa trang. Giữ 2 cột như trên màn hình rộng. */
  .insight { grid-template-columns:minmax(0,1.7fr) minmax(150px,0.62fr); gap:18px; padding:16px 18px; }
  .insightScore { border-left:1px solid var(--hairline); padding-left:18px; }
  .insightScoreNum { font-size:38px; }
  .metricGrid { grid-template-columns:repeat(2, minmax(0,1fr)); }
  .kpiGrid { grid-template-columns:repeat(3, minmax(0,1fr)); }
  .detailPage { break-before:page; }
  .dsDataTable { min-width:0; font-size:9px; }
  .dsDataTable th, .dsDataTable td { padding:5px 7px; }
  thead { display:table-header-group; }
  .dsDataTable tbody tr { break-inside:avoid; }
  .heat { font-size:8.5px; }
  .heat th { padding:5px 2px; }
  .heat th.heatLeft, .heat td.heatLeft { min-width:0; width:22%; }
  .heatCell { margin:2px 1px; padding:5px 1px; font-size:8.5px; }
  .heatTopic { padding:6px 8px 6px 0; font-size:9px; }
  .heatBlock { break-inside:avoid; }
  /* Cuộn ngang không tồn tại trên giấy — khối 12 cột đã vừa khổ nên tắt hẳn */
  .heatScroll { overflow-x:visible; }
  .traceDetailGrid { grid-template-columns:minmax(0,1fr) minmax(0,1.15fr); }
  .turnBubble { max-width:100%; }
  a { color:inherit; text-decoration:none; }
  .caseChip { color:var(--foreground); }
}
"""

# Kịch bản của bản mẫu (chuyển tab, gập/mở hàng, filter + phân trang logs, định tuyến
# hash sang trang chi tiết) cộng thêm nút in.
REPORT_JS = """
function selectTab(tab) {
  ["overall","logs","insights"].forEach(function (t) {
    var panel = document.getElementById("panel-" + t);
    var btn = document.querySelector('[data-tab="' + t + '"]');
    if (!panel || !btn) return;
    if (t === tab) {
      panel.removeAttribute("hidden");
      btn.classList.remove("evalRunTab"); btn.classList.add("evalRunTabActive");
      btn.setAttribute("aria-selected", "true");
    } else {
      panel.setAttribute("hidden", "");
      btn.classList.remove("evalRunTabActive"); btn.classList.add("evalRunTab");
      btn.setAttribute("aria-selected", "false");
    }
  });
}

function toggleDetail(detail) {
  if (!detail) return;
  if (detail.hasAttribute('hidden')) {
    detail.removeAttribute('hidden');
    if (detail.classList.contains('rowDetail')) detail.parentElement.classList.add('rowOpen');
  } else {
    detail.setAttribute('hidden', '');
    if (detail.classList.contains('rowDetail')) detail.parentElement.classList.remove('rowOpen');
  }
}

(function () {
  var groups = Array.prototype.slice.call(document.querySelectorAll('.traceGroup'));
  if (!groups.length) return;
  var pageSize = PAGE_SIZE;
  var state = { filter: 'all', page: 0 };

  function apply() {
    var filtered = groups.filter(function (g) {
      return state.filter === 'all' || g.dataset.verdict === state.filter;
    });
    var totalPages = Math.max(1, Math.ceil(filtered.length / pageSize));
    state.page = Math.min(state.page, totalPages - 1);
    groups.forEach(function (g) { g.style.display = 'none'; });
    filtered.forEach(function (g, i) {
      if (Math.floor(i / pageSize) === state.page) g.style.display = '';
    });
    document.getElementById('logsPageInfo').textContent = 'Trang ' + (state.page + 1) + ' / ' + totalPages;
    document.getElementById('logsShowing').textContent = 'Showing ' + filtered.length + '/' + groups.length + ' traces';
    document.getElementById('logsPrev').disabled = state.page === 0;
    document.getElementById('logsNext').disabled = state.page >= totalPages - 1;
  }

  document.querySelectorAll('#logsVerdictFilter .fBadge').forEach(function (btn) {
    btn.addEventListener('click', function () {
      document.querySelectorAll('#logsVerdictFilter .fBadge').forEach(function (b) {
        b.classList.remove('fBadgeActive');
      });
      btn.classList.add('fBadgeActive');
      state.filter = btn.dataset.filter;
      state.page = 0;
      apply();
    });
  });
  document.getElementById('logsPrev').addEventListener('click', function () { state.page--; apply(); });
  document.getElementById('logsNext').addEventListener('click', function () { state.page++; apply(); });
  apply();

  // Bản in không chạy qua filter/phân trang: trả mọi nhóm về mặc định để CSS in
  // (.traceGroup{display:table-row-group}) thắng được style inline display:none.
  window.addEventListener('beforeprint', function () {
    groups.forEach(function (g) { g.style.display = ''; });
  });
  window.addEventListener('afterprint', apply);
})();

(function () {
  var pages = Array.prototype.slice.call(document.querySelectorAll('#heatPages .heatBlock'));
  var info = document.getElementById('heatPageInfo');
  if (pages.length < 2 || !info) return;
  var page = 0;

  function apply() {
    pages.forEach(function (p, i) {
      if (i === page) p.removeAttribute('hidden'); else p.setAttribute('hidden', '');
    });
    info.textContent = 'Trang ' + (page + 1) + ' / ' + pages.length;
    document.getElementById('heatPrev').disabled = page === 0;
    document.getElementById('heatNext').disabled = page >= pages.length - 1;
  }

  document.getElementById('heatPrev').addEventListener('click', function () { page--; apply(); });
  document.getElementById('heatNext').addEventListener('click', function () { page++; apply(); });
  apply();
})();

function showDetail(caseId) {
  var el = document.getElementById('detail-' + caseId);
  if (!el) return false;
  document.getElementById('mainDashView').setAttribute('hidden', '');
  document.getElementById('detailView').removeAttribute('hidden');
  document.querySelectorAll('.detailPage').forEach(function (d) { d.setAttribute('hidden', ''); });
  el.removeAttribute('hidden');
  window.scrollTo(0, 0);
  return true;
}

function hideDetail() {
  document.getElementById('detailView').setAttribute('hidden', '');
  document.getElementById('mainDashView').removeAttribute('hidden');
}

function routeFromHash() {
  var h = location.hash;
  if (h.indexOf('#detail/') === 0 && showDetail(decodeURIComponent(h.slice(8)))) return;
  hideDetail();
  if (h === '#logs') selectTab('logs');
  if (h === '#insights') selectTab('insights');
}

window.addEventListener('hashchange', routeFromHash);
routeFromHash();

"""

ICON_OVERALL = (
    '<svg fill="none" height="18" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24" width="18">'
    '<rect height="9" rx="1" width="7" x="3" y="3"/><rect height="5" rx="1" width="7" x="14" y="3"/>'
    '<rect height="9" rx="1" width="7" x="14" y="12"/><rect height="5" rx="1" width="7" x="3" y="16"/></svg>'
)
ICON_LOGS = (
    '<svg fill="none" height="18" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24" width="18">'
    '<path d="m3 17 2 2 4-4"/><path d="m3 7 2 2 4-4"/><path d="M13 6h8"/><path d="M13 12h8"/>'
    '<path d="M13 18h8"/></svg>'
)
ICON_INSIGHTS = (
    '<svg fill="none" height="18" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24" width="18">'
    '<path d="M9 18h6"/><path d="M10 22h4"/>'
    '<path d="M12 2a7 7 0 0 0-4.24 12.6c.5.4.74 1 .74 1.63V17h7v-.77c0-.63.24-1.23.74-1.63A7 7 0 0 0 12 2Z"/></svg>'
)
CHEVRON = (
    '<svg class="rowChevron" fill="none" height="16" stroke="currentColor" stroke-width="2" '
    'viewBox="0 0 24 24" width="16"><path d="m6 9 6 6 6-6"/></svg>'
)


# ---------------------------------------------------------------------------
# Overall
# ---------------------------------------------------------------------------

def _hero(stats: dict[str, Any], insight: Optional[dict[str, Any]]) -> str:
    pass_pct = stats["pass_pct"]
    tone = "pass" if pass_pct >= 75 else ("warn" if pass_pct >= 50 else "fail")
    verdict_label = {"pass": "Ổn định", "warn": "Cần cải thiện", "fail": "Rủi ro cao"}[tone]
    sem = _sem(tone)
    weakest = stats["metric_stats"][0] if stats["metric_stats"] else None

    headline = (insight or {}).get("headline") or (
        f'{stats["pass_count"]}/{stats["total"]} trace đạt tiêu chí (all-pass rule)'
    )
    narrative = (insight or {}).get("narrative") or (
        f"Một trace chỉ đạt khi MỌI evaluator ≥ {PASS} — điểm trung bình cao không bù cho một "
        "tiêu chí bị trượt."
        + (f" Tiêu chí cần ưu tiên nhất là {weakest['key']} ({weakest['avg']:.3f})." if weakest else "")
    )
    findings = (insight or {}).get("findings") or []
    recommendations = [r for r in ((insight or {}).get("recommendations") or []) if r]

    reco_block = ""
    if recommendations:
        numbered = " ".join(f"{i}) {esc(item)}" for i, item in enumerate(recommendations, 1))
        reco_block = (
            '<div class="findingReco"><span class="findingRecoLabel">🔧 Đề xuất phương pháp giải quyết</span>'
            f'<p class="findingRecoText">{numbered}</p></div>'
        )

    return (
        f'<section class="insight" style="--accent:{sem["fg"]}"><div class="insightBody">'
        '<span class="insightEyebrow">💡 AI Insights · Kết luận run</span>'
        '<div class="insightHeadRow">'
        f'<span class="verdict verdictBig" style="{_pill_style(tone)}">{verdict_label}</span>'
        f'<h2 class="insightHeadline">{esc(headline)}</h2></div>'
        f'<p class="insightNarrative">{esc(narrative)}</p>'
        '<div class="insightChips">'
        f'<span class="insightChip"><strong>{len(findings) or stats["not_passed_count"]}</strong> vấn đề chính</span>'
        f'<span class="insightChip"><strong>{stats["severe_count"]}</strong> trace ưu tiên (nghiêm trọng)</span>'
        f'<span class="insightChip"><strong>{stats["below_threshold_metrics"]}/{len(stats["metric_stats"])}</strong> '
        f'tiêu chí ảnh hưởng (avg &lt;{PASS})</span>'
        + (f'<span class="insightChip">Tổng hợp bởi <strong>{esc(insight["model"])}</strong></span>'
           if (insight or {}).get("model") else "")
        + '</div>' + reco_block + '</div>'
        f'<div class="insightScore"><span class="insightScoreNum" style="color:{sem["fg"]}">{pass_pct}%</span>'
        '<span class="insightScoreLabel">tỷ lệ đạt</span>'
        f'<div class="insightMeter"><span class="insightMeterFill" style="width:{pass_pct}%;'
        f'background:{sem["fill"]}"></span></div>'
        f'<span class="insightMeterCap">{stats["pass_count"]}/{stats["total"]} đạt</span></div></section>'
    )


def _panel_run_numbers(run: dict[str, Any], stats: dict[str, Any]) -> str:
    avg = stats["avg_score"] if stats["avg_score"] is not None else _num(run.get("avg_score"))
    avg_tone = _tone_of(avg)
    total = stats["total"] or 1
    segments = "".join(
        f'<span class="distSeg" style="width:{stats[key] * 100 / total:.2f}%;background:var(--sem-{tone}-fill)"></span>'
        for key, tone in (("pass_count", "pass"), ("warn_count", "warn"), ("fail_count", "fail"))
        if stats[key]
    )
    return (
        '<section class="panel"><div class="panelHead"><div>'
        '<h3 class="panelHeadTitle">Số liệu run</h3>'
        f'<p class="panelHeadHint">{esc(run.get("dataset") or "—")} · {esc(run.get("evaluator_set") or "—")} · '
        f'{stats["total"]} trace đã chấm</p></div></div>'
        '<div class="kpiGrid">'
        f'<div class="kpiCard"><span class="kpiCardLabel">'
        f'<span class="kpiDot" style="background:var(--sem-{avg_tone}-fill)"></span>Điểm trung bình</span>'
        f'<span class="kpiCardValue" style="color:var(--sem-{avg_tone})">'
        f'{"—" if avg is None else f"{_pct(avg):.1f}%"}</span>'
        f'<span class="kpiCardSub">ngưỡng đạt theo từng metric ≥{int(PASS * 100)}%</span></div>'
        '<div class="kpiCard"><span class="kpiCardLabel">'
        '<span class="kpiDot" style="background:var(--sem-fail-fill)"></span>Cần ưu tiên</span>'
        f'<span class="kpiCardValue" style="color:var(--sem-fail)">{stats["severe_count"]}</span>'
        f'<span class="kpiCardSub">có metric &lt;{SEVERE:.2f} (severe)</span></div>'
        '<div class="kpiCard"><span class="kpiCardLabel">'
        '<span class="kpiDot" style="background:var(--muted-foreground)"></span>Tổng trace</span>'
        f'<span class="kpiCardValue">{stats["total"]}</span>'
        f'<span class="kpiCardSub">{stats["error_count"]} trace có ô lỗi lúc chấm</span></div></div>'
        + (
            f'<div class="distWrap"><div class="distBar">{segments}</div><div class="distLegend">'
            '<span class="legItem"><span class="legDot" style="background:var(--sem-pass-fill)"></span>'
            f'Đạt <strong>{stats["pass_count"]}</strong></span>'
            '<span class="legItem"><span class="legDot" style="background:var(--sem-warn-fill)"></span>'
            f'Không đạt <strong>{stats["warn_count"]}</strong></span>'
            '<span class="legItem"><span class="legDot" style="background:var(--sem-fail-fill)"></span>'
            f'Ưu tiên <strong>{stats["fail_count"]}</strong> · có metric &lt;{SEVERE:.2f} hoặc lỗi lúc chấm</span>'
            '</div></div>' if stats["total"] else ""
        )
        + '</section>'
    )


def _score_distribution_chips(rows: Iterable[dict[str, Any]], metrics: list[str]) -> str:
    """"N trace @ 0.00" — phân bố mức độ của một vấn đề, như bản mẫu."""
    buckets: dict[float, int] = {}
    for row in rows:
        scores = [
            _num(v) for key, v in (row.get("criteria_scores") or {}).items()
            if (not metrics or key in metrics)
        ]
        scores = [s for s in scores if s is not None and s < PASS]
        if scores:
            buckets[round(min(scores), 2)] = buckets.get(round(min(scores), 2), 0) + 1
    if not buckets:
        return ""
    chips = "".join(
        f'<span class="distChip" style="{_pill_style(_tone_of(value))}">{count} trace @ {value:.2f} '
        f'({"lỗi nặng" if value < SEVERE else "lỗi vừa"})</span>'
        for value, count in sorted(buckets.items())
    )
    return f'<div class="issueDistRow"><span class="blockLabel">Phân bố mức độ</span><div class="distChips">{chips}</div></div>'


def _case_chips(rows: list[dict[str, Any]]) -> str:
    return "".join(
        f'<a class="caseChip" href="#detail/{_trace_anchor(row)}">{esc(_trace_label(row))}</a>'
        for row in rows
    )


def _panel_issues(
    insight: Optional[dict[str, Any]], stats: dict[str, Any], by_trace_id: dict[str, dict[str, Any]]
) -> str:
    findings = [f for f in ((insight or {}).get("findings") or []) if isinstance(f, dict)]
    if not findings:
        note = (
            "Run không có trace nào trượt tiêu chí."
            if not stats["not_passed_count"]
            else "Run có trace trượt nhưng chưa sinh AI Insights — mở tab Insights của run trong "
                 "Eval Platform để tổng hợp, rồi xuất lại báo cáo."
        )
        return (
            '<section class="panel"><div class="panelHead"><div>'
            '<h3 class="panelHeadTitle">Vấn đề &amp; cách xử lý</h3></div></div>'
            f'<p class="emptyNote">{note}</p></section>'
        )

    rows_html = []
    for order, finding in enumerate(findings, 1):
        severity = str(finding.get("severity") or "warning")
        tone = SEVERITY_TONES.get(severity, "warn")
        sem = _sem(tone)
        metrics = [str(m) for m in (finding.get("metrics") or [])]
        traces = [by_trace_id[str(t)] for t in (finding.get("trace_ids") or []) if str(t) in by_trace_id]
        evidence = [e for e in (finding.get("evidence") or []) if e]

        sub_findings = "".join(
            '<div class="subFinding"><p class="subFindingTitle">'
            f'<span class="subFindingIdx" style="background:{sem["fill"]}">{i}</span>{esc(item)}</p></div>'
            for i, item in enumerate(evidence, 1)
        )
        rows_html.append(
            '<div class="row"><button class="rowHead" type="button" '
            'onclick="toggleDetail(this.nextElementSibling)">'
            f'<span class="rowRank" style="background:{sem["fill"]}">{order}</span>'
            f'<span class="rowMain"><span class="rowTitle">{esc(finding.get("title") or "Không có tiêu đề")}'
            '</span></span><span class="rowRight">'
            f'<span class="rowPct" style="color:{sem["fg"]}">{len(finding.get("trace_ids") or [])} trace</span>'
            f'{CHEVRON}</span></button><div class="rowDetail" hidden>'
            f'<div class="issueMeta"><span class="causePill" style="{_pill_style(tone)}">'
            f'{esc(SEVERITY_LABELS.get(severity, "Cần cải thiện"))}</span>'
            + "".join(f'<code class="metricChip">{esc(m)}</code>' for m in metrics)
            + '</div>'
            + _score_distribution_chips(traces, metrics)
            + (
                f'<div class="issueDistRow"><span class="blockLabel">{len(traces)} trace bị ảnh hưởng '
                f'— bấm để mở log chi tiết</span><div class="caseChipGrid">{_case_chips(traces)}</div></div>'
                if traces else ""
            )
            + f'<div class="issueBody"><span class="blockLabel">Reason tổng hợp</span>'
            f'<p>{esc(finding.get("summary"))}</p>'
            + (f'<span class="blockLabel">⚠ {len(evidence)} dạng lỗi cụ thể</span>{sub_findings}'
               if evidence else "")
            + '</div>'
            f'<div class="fix" style="border-left-color:{sem["fg"]}">'
            f'<span class="fixLabel" style="color:{sem["fg"]}">🔧 Fix</span>'
            f'<p class="fixDesc">{esc(finding.get("recommendation") or "Rà soát các trace bị ảnh hưởng và xử lý nguyên nhân chung nêu ở trên.")}</p>'
            '</div></div></div>'
        )

    return (
        '<section class="panel"><div class="panelHead"><div>'
        f'<h3 class="panelHeadTitle">Vấn đề &amp; cách xử lý <span class="countChip">{len(findings)}</span></h3>'
        '<p class="panelHeadHint">bấm vào 1 dòng để xem chi tiết, bằng chứng &amp; hành động đề xuất</p>'
        f'</div></div><div class="rowList">{"".join(rows_html)}</div></section>'
    )


def _panel_metric_scores(stats: dict[str, Any]) -> str:
    if not stats["metric_stats"]:
        return ""
    cards = []
    for metric in stats["metric_stats"]:
        tone = _tone_of(metric["avg"])
        sem = _sem(tone)
        na = f' · {metric["na"]} lượt lỗi' if metric["na"] else ""
        cards.append(
            '<div class="mScore"><div class="mScoreTop">'
            f'<span class="mScoreName"><code>{esc(metric["key"])}</code></span>'
            '<span class="mScoreTrack">'
            f'<span class="mScoreFill" style="width:{_pct(metric["avg"]):.1f}%;background:{sem["fill"]}"></span>'
            f'<span class="mScoreThresh" style="left:{PASS * 100:.0f}%"></span></span>'
            f'<span class="mScoreNum" style="color:{sem["fg"]}">{metric["avg"]:.3f}</span></div>'
            f'<p class="mScoreDesc">{metric["pass"]}/{metric["count"]} trace đạt ≥{PASS} · '
            f'{metric["severe"]} trace &lt;{SEVERE:.2f}{na}</p></div>'
        )
    return (
        '<section class="panel"><div class="panelHead"><div>'
        f'<h3 class="panelHeadTitle">Điểm theo tiêu chí <span class="countChip">{len(stats["metric_stats"])}</span></h3>'
        f'<p class="panelHeadHint">thang 0-1 · trung bình điểm thật của từng evaluator · vạch dọc = ngưỡng đạt '
        f'{PASS} · sắp xếp thấp → cao</p></div></div>'
        f'<div class="metricGrid">{"".join(cards)}</div></section>'
    )


def _heat_mix(value: float) -> int:
    """Độ đậm nền ô: càng xa ngưỡng theo hướng xấu/tốt thì càng đậm — như bản mẫu."""
    if value >= PASS:
        return 20 + round((value - PASS) / (1 - PASS) * 14)
    if value >= SEVERE:
        return 20 + round((PASS - value) / (PASS - SEVERE) * 5)
    return 22 + round((SEVERE - value) / SEVERE * 21)


def _heat_column_label(row: dict[str, Any]) -> str:
    """Nhãn cột — mã trace (row_id) nếu có, không thì số thứ tự cho gọn."""
    if row.get("row_id"):
        return _truncate(row["row_id"], HEATMAP_LABEL_CHARS)
    return f'#{int(row.get("index") or 0) + 1}'


def _panel_heatmap(results: list[dict[str, Any]], stats: dict[str, Any]) -> str:
    """Metric × trace: mỗi cột là một log, ô là điểm của log đó ở metric tương ứng.

    Cắt thành nhiều khối HEATMAP_CHUNK cột thay vì một bảng cuộn ngang: run vài chục
    trace là bảng rộng vài nghìn pixel, cuộn ngang thì trên giấy không cuộn được và
    bản PDF mất trắng phần bên phải.
    """
    if not stats["metric_stats"] or not results:
        return ""

    blocks = []
    for start in range(0, len(results), HEATMAP_CHUNK):
        chunk = results[start:start + HEATMAP_CHUNK]
        # Khối cuối thường thiếu cột. table-layout:fixed chia đều phần còn lại nên
        # 3 cột sẽ giãn bằng 12 cột của khối trên — chèn ô rỗng cho khớp bề rộng.
        filler = HEATMAP_CHUNK - len(chunk)
        filler_cells = '<td class="heatFiller"></td>' * filler
        head = "".join(
            f'<th title="{esc(_trace_label(row))} · {esc(_truncate(row.get("input"), 120))}">'
            f'<a href="#detail/{_trace_anchor(row)}">{esc(_heat_column_label(row))}</a></th>'
            for row in chunk
        ) + '<th class="heatFiller"></th>' * filler
        body = []
        for metric in stats["metric_stats"]:
            cells = []
            for row in chunk:
                value = _num((row.get("criteria_scores") or {}).get(metric["key"]))
                if value is None:
                    cells.append('<td><span class="heatCell heatCellNa">–</span></td>')
                    continue
                tone = _tone_of(value)
                cells.append(
                    f'<td><span class="heatCell" style="color:var(--sem-{tone});'
                    f'background:color-mix(in srgb, var(--sem-{tone}-fill) {_heat_mix(value)}%, '
                    f'var(--card))">{value:.2f}</span></td>'
                )
            body.append(
                f'<tr><td class="heatLeft heatTopic"><strong>{esc(metric["key"])}</strong>'
                f'<span>tb {metric["avg"]:.2f} · {metric["pass"]}/{metric["count"]} đạt</span></td>'
                f'{"".join(cells)}{filler_cells}</tr>'
            )
        caption = (
            f'<p class="heatChunkLabel">Trace {start + 1}–{start + len(chunk)} / {len(results)}</p>'
            if len(results) > HEATMAP_CHUNK else ""
        )
        # Chỉ khối đầu mở sẵn — các khối sau lật bằng nút ‹ › bên dưới.
        blocks.append(
            f'<div class="heatBlock"{"" if not blocks else " hidden"}>{caption}'
            f'<div class="heatScroll"><table class="heat">'
            f'<thead><tr><th class="heatLeft">Metric</th>{head}</tr></thead>'
            f'<tbody>{"".join(body)}</tbody></table></div></div>'
        )

    pager = (
        '<div class="catalogPagination">'
        '<button class="catalogPageBtn" id="heatPrev" type="button" aria-label="Trang trước">‹</button>'
        f'<span class="catalogPageInfo" id="heatPageInfo">Trang 1 / {len(blocks)}</span>'
        '<button class="catalogPageBtn" id="heatNext" type="button" aria-label="Trang sau">›</button>'
        '</div>' if len(blocks) > 1 else ""
    )
    return (
        '<section class="panel"><div class="panelHead"><div>'
        '<h3 class="panelHeadTitle">Heatmap</h3>'
        f'<p class="panelHeadHint">điểm của từng trace theo từng metric ({len(stats["metric_stats"])} metric × '
        f'{len(results)} trace) — hàng là metric, cột là mã trace; bấm mã để mở log chi tiết</p></div></div>'
        f'<div id="heatPages">{"".join(blocks)}</div>{pager}'
        + '<div class="heatLegend"><span>Điểm thấp</span><span class="heatLegendBar"></span><span>Điểm cao</span>'
        f'<span class="spacer"></span><span>0.00 → 1.00 · ngưỡng đạt {PASS} · dấu – = ô null do timeout/rớt kết nối</span>'
        '</div></section>'
    )


# ---------------------------------------------------------------------------
# Logs
# ---------------------------------------------------------------------------

def _panel_logs(results: list[dict[str, Any]], stats: dict[str, Any]) -> str:
    body = []
    for row in results:
        verdict = _row_verdict(row)
        sem = _sem(verdict)
        score = _num(row.get("score"))
        score_tone = _tone_of(score)
        anchor = _trace_anchor(row)
        input_full = _flat(row.get("input")) or "—"
        score_cell = (
            '<span class="mono-cell">—</span>' if score is None else
            '<span class="scoreCell"><span class="scoreCellTrack">'
            f'<span class="scoreCellFill" style="width:{_pct(score):.1f}%;background:var(--sem-{score_tone}-fill)">'
            f'</span></span><span class="scoreCellValue" style="color:var(--sem-{score_tone})">'
            f'{score:.2f}</span></span>'
        )
        body.append(
            f'<tbody class="traceGroup" data-verdict="{verdict}">'
            f'<tr class="traceRow" onclick="location.href=\'#detail/{anchor}\'">'
            f'<td><span class="mono-cell">{esc(_trace_label(row))}</span>'
            f'<p class="table-cell-helper" title="{esc(input_full)}">{esc(_truncate(input_full, INPUT_PREVIEW_CHARS))}</p></td>'
            f'<td class="colNum"><span class="verdictText" style="color:{sem["fg"]}">'
            f'{VERDICT_LABELS[verdict]}</span></td>'
            f'<td class="mono-cell colNum">{_fmt_score(row.get("golden"))}</td>'
            f'<td class="colNum">{score_cell}</td>'
            f'<td class="topIssue">{esc(_top_issue(row))}</td></tr></tbody>'
        )
    if not results:
        body.append('<tbody><tr><td colspan="5" class="mono-cell">Run chưa có kết quả nào.</td></tr></tbody>')

    filters = "".join(
        f'<button class="fBadge{" fBadgeActive" if value == "all" else ""}" data-filter="{value}" '
        f'type="button">{label} ({count})</button>'
        for value, label, count in (
            ("all", "All", stats["total"]),
            ("pass", "Đạt", stats["pass_count"]),
            ("warn", "Không đạt", stats["warn_count"]),
            ("fail", "Ưu tiên", stats["fail_count"]),
        )
    )
    return (
        '<section class="workspacePanel"><div class="panelToolbar"><div>'
        '<h3>Trace result table</h3>'
        '<p>Mỗi dòng là một trace của run. Bấm vào dòng để mở trang chi tiết: input/output thật và '
        'điểm + reasoning theo từng tiêu chí.</p></div></div>'
        f'<div class="logsFilterRow"><div class="filterGroup" id="logsVerdictFilter">{filters}</div>'
        f'<span class="logsShowing" id="logsShowing">Showing {stats["total"]}/{stats["total"]} traces</span></div>'
        '<div class="dsTableFrame"><table class="dsDataTable">'
        '<colgroup><col style="width:44%"><col style="width:11%"><col style="width:9%">'
        '<col style="width:18%"><col style="width:18%"></colgroup><thead><tr>'
        '<th>Trace</th><th class="colNum">Verdict</th><th class="colNum">Golden</th>'
        '<th class="colNum">Score</th><th>Top issue</th>'
        f'</tr></thead>{"".join(body)}</table></div>'
        '<div class="catalogPagination">'
        '<button class="catalogPageBtn" id="logsPrev" type="button" aria-label="Trang trước">‹</button>'
        '<span class="catalogPageInfo" id="logsPageInfo">Trang 1 / 1</span>'
        '<button class="catalogPageBtn" id="logsNext" type="button" aria-label="Trang sau">›</button>'
        '</div></section>'
    )


# ---------------------------------------------------------------------------
# Insights
# ---------------------------------------------------------------------------

def _panel_insights(
    insight: Optional[dict[str, Any]], stats: dict[str, Any], by_trace_id: dict[str, dict[str, Any]]
) -> str:
    findings = [f for f in ((insight or {}).get("findings") or []) if isinstance(f, dict)]
    if not findings:
        note = (
            f'Toàn bộ {stats["total"]} trace đều đạt mọi tiêu chí — không có nhóm lỗi nào để diễn giải.'
            if not stats["not_passed_count"]
            else 'Run này chưa có kết luận AI Insights được lưu. Mở tab Insights của run trong '
                 'Eval Platform để sinh, rồi xuất lại báo cáo.'
        )
        return (
            '<section class="panel"><div class="panelHead"><div>'
            '<h3 class="panelHeadTitle">AI Insights</h3></div></div>'
            f'<p class="emptyNote">{note}</p></section>'
        )

    avg = stats["avg_score"]
    intro = (
        'Phần dưới đây không lặp lại số liệu ở tab Overall mà diễn giải ý nghĩa thực tế của các con số đó. '
        f'{stats["pass_count"]}/{stats["total"]} trace đạt toàn bộ tiêu chí'
        + (f' (điểm trung bình {avg:.3f}/1.0)' if avg is not None else '')
        + f', {stats["not_passed_count"]} trace còn lại chứa ít nhất một trong các vấn đề dưới đây.'
    )

    cards = []
    for order, finding in enumerate(findings, 1):
        severity = str(finding.get("severity") or "warning")
        tone = SEVERITY_TONES.get(severity, "warn")
        sem = _sem(tone)
        traces = [by_trace_id[str(t)] for t in (finding.get("trace_ids") or []) if str(t) in by_trace_id]
        metrics = [str(m) for m in (finding.get("metrics") or [])]
        evidence = [e for e in (finding.get("evidence") or []) if e]
        impact = (
            '<button class="findingImpact findingImpactBtn" type="button" '
            'onclick="toggleDetail(this.closest(\'.findingTop\').nextElementSibling)">'
            f'{len(traces)} trace bị ảnh hưởng {CHEVRON}</button>'
            if traces else ""
        )
        cards.append(
            f'<div class="findingCard" style="border-left-color:{sem["fg"]}"><div class="findingTop">'
            f'<span class="findingIdx" style="background:{sem["fill"]}">{order}</span>'
            f'<span class="findingSeverity" style="{_pill_style(tone)}">'
            f'{esc(SEVERITY_LABELS.get(severity, "Cần cải thiện"))}</span>{impact}</div>'
            + (f'<div class="findingCaseList" hidden><div class="caseChipGrid">{_case_chips(traces)}</div></div>'
               if traces else "")
            + f'<h4 class="findingHeadline">{esc(finding.get("title") or "Không có tiêu đề")}</h4>'
            + (
                '<p class="findingMetricNote"><span class="findingMetricNoteLabel">Rubric/metric liên quan:</span> '
                + " ".join(f'<code class="metricChip">{esc(m)}</code>' for m in metrics) + '</p>'
                if metrics else ""
            )
            + f'<p class="findingBody">{esc(finding.get("summary"))}</p>'
            + "".join(f'<p class="findingEvidence">{esc(item)}</p>' for item in evidence)
            + '<div class="findingReco"><span class="findingRecoLabel">Đề xuất</span>'
            f'<p class="findingRecoText">{esc(finding.get("recommendation") or "Rà soát các trace liên quan và xử lý nguyên nhân chung nêu trong reason tổng hợp.")}</p>'
            '</div></div>'
        )

    return (
        '<section class="panel"><div class="panelHead"><div>'
        '<h3 class="panelHeadTitle">AI Insights</h3>'
        '<p class="panelHeadHint">Nhận định về tác động thực tế — dành cho người ra quyết định sản phẩm</p>'
        f'</div></div><p class="insightsIntro">{esc(intro)}</p>'
        f'<div class="findingsList">{"".join(cards)}</div></section>'
    )


# ---------------------------------------------------------------------------
# Trang chi tiết trace
# ---------------------------------------------------------------------------

def _detail_pages(run: dict[str, Any], results: list[dict[str, Any]]) -> str:
    pages = []
    for row in results:
        anchor = _trace_anchor(row)
        verdict = _row_verdict(row)
        sem = _sem(verdict)
        score = _num(row.get("score"))
        golden = _num(row.get("golden"))
        scores = row.get("criteria_scores") or {}
        reasons = row.get("criteria_reasons") or {}

        bubbles = [
            '<div class="turnBubble turnUser"><span class="turnRole">Input</span>'
            f'<div class="turnContent">{esc(row.get("input") or "—")}</div></div>',
            '<div class="turnBubble turnAssistant"><span class="turnRole">Output của hệ thống</span>'
            f'<div class="turnContent">{esc(row.get("output") or "—")}</div></div>',
        ]
        if row.get("expected"):
            bubbles.append(
                '<div class="turnBubble turnAssistant turnExpected"><span class="turnRole">Đáp án chuẩn</span>'
                f'<div class="turnContent">{esc(row["expected"])}</div></div>'
            )

        cards = [
            '<div class="boGroupLabel">Golden-match</div>'
            f'<div class="metricCardLog{" metricCardNa" if golden is None else ""}" '
            f'style="border-left-color:var(--sem-{_tone_of(golden)})"><div class="metricCardTop">'
            '<b>Golden</b><code class="metricCardKey">token-F1</code>'
            + (
                '<span class="naTag">không chấm được</span>' if golden is None else
                f'<span class="metricCardScore" style="{_pill_style(_tone_of(golden))}">{golden:.2f}</span>'
            )
            + '</div><p class="metricCardReasonP">Độ trùng token giữa output và đáp án chuẩn — heuristic, '
            'không gọi LLM.</p></div>'
        ]
        if scores or reasons:
            cards.append('<div class="boGroupLabel">LLM-as-judge theo tiêu chí</div>')
            for key in dict.fromkeys([*scores, *reasons]):
                value = _num(scores.get(key))
                tone = _tone_of(value)
                cards.append(
                    f'<div class="metricCardLog{" metricCardNa" if value is None else ""}" '
                    f'style="border-left-color:var(--sem-{tone})"><div class="metricCardTop">'
                    # Bản mẫu có cả tên hiển thị lẫn key vì hai thứ khác nhau; ở đây
                    # evaluator chỉ có một tên duy nhất nên in lại lần nữa là thừa.
                    f'<b>{esc(key)}</b>'
                    + (
                        '<span class="naTag">không chấm được</span>' if value is None else
                        f'<span class="metricCardScore" style="{_pill_style(tone)}">{value:.2f}</span>'
                    )
                    + f'</div><p class="metricCardReasonP">{esc(reasons.get(key) or "Không có reasoning")}</p></div>'
                )

        pages.append(
            f'<div class="pageShell detailPage" id="detail-{anchor}" hidden><header class="topHeader">'
            '<div class="topHeaderInner"><div>'
            '<div class="crumb"><a class="backLink" href="#logs">← Quay lại danh sách Logs</a></div>'
            f'<h1 class="pageTitle">{esc(_trace_label(row))}</h1>'
            f'<p class="pageSub">{esc(run.get("name") or run.get("id"))} · '
            f'<span style="color:{sem["fg"]};font-weight:700">{VERDICT_LABELS[verdict]}</span> · '
            f'Score {_fmt_score(score)} · Golden {_fmt_score(golden)}</p>'
            '</div></div></header><div class="dash"><div class="traceDetailInner">'
            f'<p class="traceDetailId">{esc(run.get("dataset_code") or run.get("dataset") or "")}/{anchor}</p>'
            '<div class="traceDetailGrid"><div class="traceDetailLeft">'
            '<p class="detailSectionLabel">Nội dung trace</p>'
            f'<div class="transcript">{"".join(bubbles)}</div></div>'
            '<div class="traceDetailRight"><p class="detailSectionLabel">Đánh giá theo tiêu chí</p>'
            f'{"".join(cards)}</div></div></div></div></div>'
        )
    return f'<div id="detailView" hidden>{"".join(pages)}</div>'


# ---------------------------------------------------------------------------
# API của module
# ---------------------------------------------------------------------------

def build_report_html(run: dict[str, Any], generated_at: Optional[datetime] = None) -> str:
    """Toàn bộ báo cáo trong một chuỗi HTML — không đọc DB, nhận sẵn run đã fetch."""
    results = run.get("results") or []
    stats = compute_stats(results)
    by_trace_id = _rows_by_trace_id(results)
    insight = run.get("insight_summary") if isinstance(run.get("insight_summary"), dict) else None
    if insight is not None and not insight.get("findings") and not insight.get("headline"):
        insight = None  # {"has_failures": False} — run sạch, không có kết luận để in
    generated = generated_at or datetime.now(timezone.utc).astimezone()

    title = f'Báo cáo Offline Eval — {run.get("name") or run.get("id")}'
    summary_items = [
        ("Run ID", run.get("id")),
        ("Dataset", run.get("dataset")),
        ("Evaluation set", run.get("evaluator_set")),
        ("Trạng thái", STATUS_LABELS.get(str(run.get("status")), run.get("status"))),
        ("Tạo lúc", _fmt_dt(run.get("created_at"))),
        ("Xuất báo cáo", _fmt_dt(generated)),
    ]

    return (
        '<!DOCTYPE html>\n<html lang="vi"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f'<title>{esc(title)}</title><style>{REPORT_CSS}</style></head><body>'
        '<div class="pageShell" id="mainDashView"><header class="topHeader"><div class="topHeaderInner"><div>'
        '<div class="crumb">Offline Eval · Chi tiết run</div>'
        f'<h1 class="pageTitle">{esc(run.get("name") or run.get("id"))}</h1>'
        f'<p class="pageSub">{esc(run.get("dataset") or "—")} · {esc(run.get("evaluator_set") or "—")}</p>'
        + (f'<p class="pageSub" style="color:var(--sem-fail)">Lỗi run: {esc(run.get("error"))}</p>'
           if run.get("status") == "failed" and run.get("error") else "")
        + '</div></div></header><div class="dash"><div class="detailSummaryBar">'
        + "".join(
            f'<div class="detailSummaryItem"><span class="detailSummaryLabel">{esc(label)}</span>'
            f'<span class="detailSummaryValue">{esc(value or "—")}</span></div>'
            for label, value in summary_items
        )
        + '</div><div class="evalRunTabs">'
        '<div class="evalRunTabList" role="tablist" aria-label="Eval run views">'
        f'<button aria-selected="true" class="evalRunTabActive" data-tab="overall" role="tab" type="button" '
        f'onclick="selectTab(\'overall\')">{ICON_OVERALL}<span>Overall</span></button>'
        f'<button aria-selected="false" class="evalRunTab" data-tab="logs" role="tab" type="button" '
        f'onclick="selectTab(\'logs\')">{ICON_LOGS}<span>Logs</span><b>{stats["total"]}</b></button>'
        f'<button aria-selected="false" class="evalRunTab" data-tab="insights" role="tab" type="button" '
        f'onclick="selectTab(\'insights\')">{ICON_INSIGHTS}<span>Insights</span></button></div>'
        '<section id="panel-overall" role="tabpanel">'
        + _hero(stats, insight)
        + _panel_run_numbers(run, stats)
        + _panel_issues(insight, stats, by_trace_id)
        + _panel_metric_scores(stats)
        + _panel_heatmap(results, stats)
        + '</section><section hidden id="panel-logs" role="tabpanel">'
        + _panel_logs(results, stats)
        + '</section><section hidden id="panel-insights" role="tabpanel">'
        + _panel_insights(insight, stats, by_trace_id)
        + '</section></div>'
        '<p class="reportFoot">Báo cáo sinh tự động từ Eval Platform lúc '
        f'{esc(_fmt_dt(generated))} · ngưỡng đạt {PASS} · all-pass rule: một trace chỉ đạt khi MỌI '
        'evaluator đều ≥ ngưỡng.</p>'
        '</div></div>'
        + _detail_pages(run, results)
        + f'<script>{REPORT_JS.replace("PAGE_SIZE", str(LOGS_PAGE_SIZE))}</script></body></html>'
    )


def report_filename(run: dict[str, Any]) -> str:
    return f'bao-cao-{_slugify(run.get("name") or "run")}-{_slugify(run.get("id") or "")}.html'


def run_report(slug: str, run_id: str) -> tuple[str, str]:
    """(tên file, HTML) của báo cáo — nguồn dữ liệu là run đã lưu, không gọi LLM."""
    check_slug(slug)
    run = offlineEvalModel.find_detail(slug, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail=f"Run '{run_id}' không tồn tại")
    if run.get("status") in ("queued", "running"):
        raise HTTPException(
            status_code=409,
            detail=f"Run đang ở trạng thái '{run['status']}' — đợi chạy xong rồi mới xuất báo cáo được.",
        )
    return report_filename(run), build_report_html(run)
