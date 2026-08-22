# Q&A Offline Eval Calibration Dataset Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Tạo một CSV 30 dòng, bám PDF thủ tục 2.000635, để kiểm tra offline evaluation set “Q&A · Chất lượng câu trả lời”.

**Architecture:** CSV chứa dữ liệu chuẩn (`question`, `reference_answer`, `key_points`, trích dẫn nguồn) và `output` giả lập ở nhiều mức chất lượng. Các nhãn calibration được lưu riêng, không đưa vào judge, để người kiểm thử so sánh kết quả thực tế của bốn evaluator với kỳ vọng.

**Tech Stack:** CSV UTF-8 BOM, JSON-in-cell, PowerShell `Import-Csv`/`ConvertFrom-Json`, Python standard library `csv` cho kiểm tra chéo.

## Global Constraints

- Nguồn sự thật: `backend/data_source/giang/chi-tiet-thu-tuc-2.000635-1785077905615.pdf`.
- Đầu ra gồm đúng 30 dòng dữ liệu và một dòng header.
- Có đúng 6 dòng cho mỗi calibration band A, B, C, D, E.
- `key_points`, `tags`, `expected_metric_bands` là JSON hợp lệ trong ô CSV.
- Không bịa thời hạn cụ thể khi PDF ghi “Không xác định”.
- Câu ngoài phạm vi phải có reference answer nói rõ tài liệu không cung cấp thông tin.
- File phải đọc đúng tiếng Việt và có UTF-8 BOM.

---

### Task 1: Tạo CSV calibration

**Files:**
- Create: `output/datasets/qa-quality-offline-eval-calibration.csv`

**Interfaces:**
- Consumes: PDF thủ tục 2.000635 và design spec đã duyệt.
- Produces: CSV với các cột `id,question,output,reference_answer,key_points,source_quote,source_page,tags,must_pass,expected_metric_bands,expected_verdict`.

- [ ] **Step 1: Xác nhận artifact chưa tồn tại**

Run:

```powershell
Test-Path 'output/datasets/qa-quality-offline-eval-calibration.csv'
```

Expected: `False` trước khi tạo mới; nếu đã tồn tại, đọc và bảo toàn thay đổi không thuộc tác vụ.

- [ ] **Step 2: Viết 30 test case vào CSV**

Tạo đúng header đã nêu trong Interfaces. Nội dung phải phủ 10 nhóm: thông tin thủ tục; phí; hình thức nộp; nộp trực tuyến; giấy tờ tùy thân; bưu chính; ủy quyền; xử lý hồ sơ; từ chối giải quyết; căn cứ/kết quả xử lý.

Phân bố lỗi phải gồm: hoàn toàn đúng; diễn đạt đúng; thiếu ý nhỏ; thiếu ý quan trọng; sai số liệu; mâu thuẫn; pha trộn đúng-sai; bịa thông tin; lan man; lạc đề; từ chối đúng; từ chối sai.

- [ ] **Step 3: Chuyển encoding sang UTF-8 BOM**

Run:

```powershell
$path = Resolve-Path 'output/datasets/qa-quality-offline-eval-calibration.csv'
$content = [System.IO.File]::ReadAllText($path)
[System.IO.File]::WriteAllText($path, $content, [System.Text.UTF8Encoding]::new($true))
```

### Task 2: Kiểm chứng CSV và nguồn dữ liệu

**Files:**
- Verify: `output/datasets/qa-quality-offline-eval-calibration.csv`
- Read: `backend/data_source/giang/chi-tiet-thu-tuc-2.000635-1785077905615.pdf`

**Interfaces:**
- Consumes: CSV từ Task 1.
- Produces: bằng chứng CSV parse được, đúng schema/phân bố và các trích dẫn phù hợp nguồn.

- [ ] **Step 1: Kiểm tra số dòng, schema, ID và trường bắt buộc bằng PowerShell**

Run:

```powershell
$rows = Import-Csv 'output/datasets/qa-quality-offline-eval-calibration.csv'
$required = 'id','question','output','reference_answer','key_points','source_quote','source_page','tags','must_pass','expected_metric_bands','expected_verdict'
$missingColumns = $required | Where-Object { $_ -notin $rows[0].PSObject.Properties.Name }
$duplicateIds = $rows | Group-Object id | Where-Object Count -gt 1
$emptyRequired = $rows | Where-Object { -not $_.id -or -not $_.question -or -not $_.output -or -not $_.reference_answer }
[pscustomobject]@{Rows=$rows.Count; MissingColumns=$missingColumns.Count; DuplicateIds=$duplicateIds.Count; EmptyRequired=$emptyRequired.Count}
```

Expected: `Rows=30`, các số còn lại bằng `0`.

- [ ] **Step 2: Kiểm tra JSON-in-cell và phân bố A-E**

Run:

```powershell
$rows = Import-Csv 'output/datasets/qa-quality-offline-eval-calibration.csv'
$parsed = foreach ($row in $rows) {
  $null = $row.key_points | ConvertFrom-Json
  $null = $row.tags | ConvertFrom-Json
  $bands = $row.expected_metric_bands | ConvertFrom-Json
  $bands.'answer-correctness'
}
$parsed | Group-Object | Sort-Object Name | Select-Object Name,Count
```

Expected: A, B, C, D, E đều có `Count=6`.

- [ ] **Step 3: Kiểm tra chéo bằng Python CSV parser và BOM**

Run:

```powershell
$env:PYTHONIOENCODING='utf-8'
@'
from pathlib import Path
import csv, json
p = Path('output/datasets/qa-quality-offline-eval-calibration.csv')
raw = p.read_bytes()
assert raw.startswith(b'\xef\xbb\xbf')
with p.open(encoding='utf-8-sig', newline='') as f:
    rows = list(csv.DictReader(f))
assert len(rows) == 30
for row in rows:
    assert isinstance(json.loads(row['key_points']), list)
    assert isinstance(json.loads(row['tags']), dict)
    bands = json.loads(row['expected_metric_bands'])
    assert set(bands) == {'answer-correctness', 'accuracy', 'completeness', 'relevance'}
print('CSV verification passed:', len(rows), 'rows')
'@ | python -
```

Expected: `CSV verification passed: 30 rows`.

- [ ] **Step 4: Đối chiếu thủ công các fact rủi ro cao**

Đối chiếu tối thiểu các giá trị: mã thủ tục `2.000635`; phí `8.000 VNĐ`; thời hạn giải quyết `Không xác định`; phản hồi biểu mẫu trực tuyến tối đa một ngày; văn bản ủy quyền không cần chứng thực cho nhóm thân nhân được liệt kê; hồ sơ bưu chính kèm bản sao có chứng thực; giấy tờ nước ngoài phải hợp pháp hóa lãnh sự trừ trường hợp được miễn.

- [ ] **Step 5: Kiểm tra worktree chỉ chứa thay đổi thuộc tác vụ**

Run:

```powershell
git status --short
```

Expected: không stage hoặc sửa `frontend/src/components/databuilder/StepEvaluator.jsx`, `backend/data_source/` hay các file người dùng có sẵn ngoài artifact/spec/plan của tác vụ.

- [ ] **Step 6: Commit artifact và implementation plan**

```powershell
git add -f -- 'docs/superpowers/plans/2026-08-06-qa-offline-eval-calibration-dataset.md'
git add -- 'output/datasets/qa-quality-offline-eval-calibration.csv'
git commit -m "testdata: add Q&A offline eval calibration CSV"
```
