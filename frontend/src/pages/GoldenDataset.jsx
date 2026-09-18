import { useEffect, useMemo, useState } from 'react';
import PageHeader from '../components/PageHeader.jsx';
import GoldenItemModal from '../components/GoldenItemModal.jsx';
import GoldenSuiteModal from '../components/GoldenSuiteModal.jsx';
import { tableBody } from '../components/DataState.jsx';
import { PlusIcon, SearchIcon, PenIcon, TrashIcon } from '../components/Icons.jsx';
import { api } from '../utils/api.js';
import { useApi } from '../hooks/useApi.js';
import { toast } from '../components/Toaster.jsx';
import { confirmDialog } from '../components/ConfirmDialog.jsx';

// Trang quản lý Golden Dataset — bộ câu + suite (bộ dataset), lưu trên MongoDB.
// Dropdown chọn: bộ câu (code thường) hoặc suite (value dạng "suite:<code>").
export default function GoldenDataset() {
  const dsQ = useApi(api.goldenDatasets);
  const suitesQ = useApi(api.goldenSuites);
  const [code, setCode] = useState('');
  const [search, setSearch] = useState('');
  const [category, setCategory] = useState('all');
  const [difficulty, setDifficulty] = useState('all');
  const [editing, setEditing] = useState(null); // item modal: null=đóng, {}=tạo mới, item=edit
  const [suiteModal, setSuiteModal] = useState(null); // null=đóng, {}=tạo mới, suite=edit
  const [importing, setImporting] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [notice, setNotice] = useState(null);
  const [warning, setWarning] = useState(null);
  // Tên người duyệt — nhớ lại giữa các phiên. Có tên cụ thể mới là "đã duyệt": ghi
  // reviewed_by rỗng thì không khác gì chưa duyệt, chỉ khác là trông như đã xong.
  const [reviewer, setReviewer] = useState(() => localStorage.getItem('golden-reviewer') || '');
  // Trước đây luôn gửi limit:200 cố định — bộ câu hơn 200 mục bị cắt mất phần
  // đuôi mà không có dấu hiệu nào. Backend đã nhận offset và trả total, nên
  // phân trang thật phía server.
  const [page, setPage] = useState(0);
  const [perPage, setPerPage] = useState(50);
  useEffect(() => {
    localStorage.setItem('golden-reviewer', reviewer);
  }, [reviewer]);

  const current = (dsQ.data || []).find((d) => d.code === code);
  const reviewedPct =
    current?.items_count > 0
      ? Math.round(((current.reviewed_count || 0) / current.items_count) * 100)
      : null;

  // Duyệt từng mục một, cố ý KHÔNG có nút "duyệt tất cả": duyệt là đọc rồi xác nhận
  // đúng, gộp thành một cú bấm thì chỉ còn là đóng dấu cho có.
  async function markReviewed(item) {
    if (!reviewer.trim()) {
      setNotice('Điền tên người duyệt ở ô bên trên trước đã.');
      return;
    }
    try {
      await api.updateGoldenItem(item.dataset_code || code, item.id, {
        reviewed_by: reviewer.trim(),
        reviewed_at: new Date().toISOString().slice(0, 10),
      });
      itemsQ.reload();
      dsQ.reload();
    } catch (err) {
      toast.error(`Không ghi được trạng thái duyệt: ${err.message}`);
    }
  }

  const isSuite = code.startsWith('suite:');
  const suiteCode = isSuite ? code.slice(6) : null;
  const currentSuite = (suitesQ.data || []).find((s) => s.code === suiteCode);

  // Auto chọn bộ câu đầu tiên khi load xong danh sách
  useEffect(() => {
    if (!code && dsQ.data?.length) setCode(dsQ.data[0].code);
  }, [dsQ.data, code]);

  const itemsQ = useApi(
    () => {
      const params = { search, category, difficulty, limit: perPage, offset: page * perPage };
      if (isSuite) return api.goldenSuiteItems(suiteCode, params);
      if (code) return api.goldenItems(code, params);
      return Promise.resolve({ items: [], total: 0 });
    },
    [code, search, category, difficulty, page, perPage],
  );

  // Đổi bộ câu hoặc bộ lọc thì về trang 1 — giữ trang cũ sẽ rơi vào vùng trống
  useEffect(() => {
    setPage(0);
  }, [code, search, category, difficulty]);

  const totalItems = itemsQ.data?.total ?? 0;
  const pageCount = Math.max(1, Math.ceil(totalItems / perPage));

  // Options category build từ items đang hiển thị
  const categories = useMemo(() => {
    const set = new Set(
      (itemsQ.data?.items || []).map((it) => it.metadata?.category).filter(Boolean),
    );
    if (category !== 'all') set.add(category);
    return [...set].sort();
  }, [itemsQ.data, category]);

  function reloadAll() {
    dsQ.reload();
    suitesQ.reload();
    itemsQ.reload();
  }

  async function importSeed(payload) {
    setImporting(true);
    setNotice(null);
    try {
      const res = await api.importGolden(payload);
      setNotice(`Import "${res.dataset}": ${res.inserted} mới, ${res.updated} cập nhật.`);
      toast.success(`Import "${res.dataset}" hoàn tất — ${res.inserted} mới, ${res.updated} cập nhật`);
      dsQ.reload();
      suitesQ.reload();
      if (code === res.dataset) itemsQ.reload();
      else setCode(res.dataset);
    } catch (err) {
      setNotice(`Import lỗi: ${err.message}`);
      toast.error(`Import thất bại: ${err.message}`);
    } finally {
      setImporting(false);
    }
  }

  // Engine offline eval chỉ đọc collection `dataset_rows`, không đọc golden_items —
  // không xuất thì bộ câu chỉ xem/sửa/tải về được, không bấm chạy được.
  async function exportToDataset() {
    setExporting(true);
    setNotice(null);
    try {
      const res = await api.exportGoldenToDataset(code, {});
      setNotice(`Đã tạo dataset "${res.dataset.name}" (${res.rows} dòng). ${res.note}`);
      setWarning(res.warning || null);
      toast.success(`Đã xuất ${res.rows} dòng sang Datasets — nhớ điền cột response`);
    } catch (err) {
      setNotice(`Xuất lỗi: ${err.message}`);
      toast.error(`Không xuất được: ${err.message}`);
    } finally {
      setExporting(false);
    }
  }

  async function removeItem(item) {
    if (!(await confirmDialog(`Xoá item ${item.id}?`))) return;
    try {
      await api.deleteGoldenItem(code, item.id);
      toast.success(`Đã xoá item ${item.id}`);
      reloadAll();
    } catch (err) {
      setNotice(`Xoá lỗi: ${err.message}`);
      toast.error(`Không xoá được item: ${err.message}`);
    }
  }

  async function removeSuite() {
    if (!(await confirmDialog(`Xoá suite ${suiteCode}? (Các bộ câu bên trong giữ nguyên)`))) return;
    try {
      await api.deleteGoldenSuite(suiteCode);
      toast.success(`Đã xoá suite ${suiteCode}`);
      setCode(dsQ.data?.[0]?.code || '');
      suitesQ.reload();
    } catch (err) {
      setNotice(`Xoá suite lỗi: ${err.message}`);
      toast.error(`Không xoá được suite: ${err.message}`);
    }
  }

  const total = itemsQ.data?.total;

  return (
    <div className="page-shell ds-page-shell runs-page">
      <PageHeader
        breadcrumbs={[{ label: 'Runs' }, { label: 'Golden Dataset' }]}
        title="Golden Dataset"
        subtitle={
          isSuite
            ? `Suite "${currentSuite?.name ?? suiteCode}" — ${total ?? '…'} item gộp từ ${
                itemsQ.data?.datasets?.length ?? '…'
              } bộ câu.`
            : `${total ?? '…'} item — ground-truth đã được người review, lưu trên MongoDB.`
        }
        actions={
          <>
            <button
              className="secondary-button"
              type="button"
              disabled={importing}
              onClick={() => importSeed()}
            >
              {importing ? 'Đang import…' : 'Import JSONL'}
            </button>
            <button
              className="secondary-button"
              type="button"
              disabled={importing}
              onClick={() =>
                importSeed({ file: 'dataset.csv', code: 'qa-dataset', name: 'QA Dataset' })
              }
            >
              Import CSV
            </button>
            <button className="secondary-button" type="button" onClick={() => setSuiteModal({})}>
              New suite
            </button>
            <button
              className="secondary-button"
              disabled={!code || isSuite || exporting || !total}
              title={
                isSuite
                  ? 'Chọn một bộ câu — suite chưa xuất được'
                  : 'Tạo dataset từ bộ câu này để chạy được ở màn Runs. Cột response để rỗng, phải chạy app rồi điền vào.'
              }
              type="button"
              onClick={exportToDataset}
            >
              {exporting ? 'Đang xuất…' : 'Xuất sang Datasets'}
            </button>
            <button
              className="primary-button"
              type="button"
              disabled={!code || isSuite}
              title={isSuite ? 'Chọn một bộ câu để thêm item (suite chỉ gộp để xem/chạy eval)' : undefined}
              onClick={() => setEditing({})}
            >
              <PlusIcon />
              Add item
            </button>
          </>
        }
      />
      <div className="dataset-module">
        <section aria-label="Golden dataset items">
          <div className="toolbar golden-toolbar" role="toolbar" aria-label="Bộ lọc golden items" style={{ marginBottom: 12 }}>
            <label className="search">
              <SearchIcon size={14} />
              <span className="sr-only">Tìm item</span>
              <input
                autoComplete="off"
                placeholder="Tìm theo id, input, expected output…"
                type="search"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            </label>
            <select aria-label="Dataset" value={code} onChange={(e) => setCode(e.target.value)}>
              <optgroup label="Bộ câu">
                {(dsQ.data || []).map((d) => (
                  <option key={d.code} value={d.code}>
                    {d.name} ({d.items_count})
                  </option>
                ))}
              </optgroup>
              {(suitesQ.data?.length ?? 0) > 0 && (
                <optgroup label="Bộ dataset (suite)">
                  {suitesQ.data.map((s) => (
                    <option key={s.code} value={`suite:${s.code}`}>
                      {s.name} ({s.datasets_count} bộ · {s.items_count} items)
                    </option>
                  ))}
                </optgroup>
              )}
            </select>
            {isSuite && currentSuite && (
              <>
                <button
                  className="btn icon ghost"
                  type="button"
                  aria-label={`Sửa suite ${suiteCode}`}
                  onClick={() => setSuiteModal(currentSuite)}
                >
                  <PenIcon />
                </button>
                <button
                  className="btn icon ghost"
                  type="button"
                  aria-label={`Xoá suite ${suiteCode}`}
                  onClick={removeSuite}
                >
                  <TrashIcon />
                </button>
              </>
            )}
            <select aria-label="Category" value={category} onChange={(e) => setCategory(e.target.value)}>
              <option value="all">Mọi category</option>
              {categories.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
            <select aria-label="Difficulty" value={difficulty} onChange={(e) => setDifficulty(e.target.value)}>
              <option value="all">Mọi difficulty</option>
              <option value="easy">easy</option>
              <option value="medium">medium</option>
              <option value="hard">hard</option>
            </select>
            <div className="spacer" />
            {!isSuite && (
              <input
                aria-label="Tên người duyệt"
                className="ds-input golden-reviewer"
                placeholder="Tên người duyệt…"
                style={{ width: 168 }}
                value={reviewer}
                onChange={(e) => setReviewer(e.target.value)}
              />
            )}
            <div aria-live="polite" className="list-summary">
              <span>
                <strong>{total ?? '…'}</strong> items
              </span>
            </div>
          </div>

          {/* Độ phủ duyệt — con số quan trọng nhất của một bộ mang tên "golden", mà
              trước đây không hiện ở đâu cả. */}
          {!isSuite && reviewedPct !== null && (
            <div className={`golden-review-bar${reviewedPct === 100 ? ' is-ok' : ''}`}>
              <strong>
                {current.reviewed_count || 0}/{current.items_count} mục đã có người duyệt
                ({reviewedPct}%)
              </strong>
              {reviewedPct < 100 && (
                <span>
                  Bộ này là THƯỚC ĐO. Phần chưa duyệt là do máy sinh, chưa ai xác nhận
                  đúng — chấm điểm bằng nó thì sai mà không có gì báo.
                </span>
              )}
            </div>
          )}

          {notice && (
            <p aria-live="polite" className="muted" style={{ margin: '0 0 12px', fontSize: 14 }}>
              {notice}
            </p>
          )}
          {warning && (
            <div className="ds-upload-warning" style={{ marginBottom: 12 }}>
              <strong>Xuất rồi, nhưng thước chưa hiệu chuẩn</strong>
              <p>{warning}</p>
              <button className="link-inline" type="button" onClick={() => setWarning(null)}>
                Đã hiểu
              </button>
            </div>
          )}
          <div className="tbl-wrap">
            <div className="tbl-scroll">
              <table className="tbl">
                <thead>
                  <tr>
                    <th scope="col">ID</th>
                    <th scope="col">Input</th>
                    <th scope="col">Expected output</th>
                    <th scope="col">Reviewed</th>
                    <th scope="col">Category</th>
                    <th scope="col">Difficulty</th>
                    <th scope="col">Tags</th>
                    {isSuite ? (
                      <th scope="col">Dataset</th>
                    ) : (
                      <th aria-label="Row actions" className="col-actions" scope="col" />
                    )}
                  </tr>
                </thead>
                <tbody>
                  {tableBody(
                    { ...itemsQ, data: itemsQ.data?.items },
                    8,
                    (items) =>
                      items.map((it) => (
                        <tr key={`${it.dataset_code}:${it.id}`}>
                          <td className="mono">{it.id}</td>
                          <td
                            className="muted"
                            style={{ maxWidth: 260, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}
                            title={it.input}
                          >
                            {it.input}
                          </td>
                          <td
                            className="muted"
                            style={{ maxWidth: 300, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}
                            title={it.expected_output}
                          >
                            {it.expected_output}
                          </td>
                          <td>
                            {it.reviewed_by ? (
                              <div className="dset-name">
                                <span className="n">{it.reviewed_by}</span>
                                <span className="id">{it.reviewed_at || ''}</span>
                              </div>
                            ) : (
                              <button
                                className="golden-approve"
                                disabled={isSuite}
                                title={
                                  reviewer.trim()
                                    ? `Xác nhận mục này đúng, ghi tên ${reviewer.trim()}`
                                    : 'Điền tên người duyệt ở thanh trên trước'
                                }
                                type="button"
                                onClick={() => markReviewed(it)}
                              >
                                ✓ duyệt
                              </button>
                            )}
                          </td>
                          <td>{it.metadata?.category ? <span className="chip">{it.metadata.category}</span> : '—'}</td>
                          <td>{it.metadata?.difficulty ? <span className="chip mono">{it.metadata.difficulty}</span> : '—'}</td>
                          <td>
                            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4 }}>
                              {(it.metadata?.tags || []).map((t) => (
                                <span className="tag" key={t}>
                                  {t}
                                </span>
                              ))}
                            </div>
                          </td>
                          {isSuite ? (
                            <td>
                              <span className="chip mono">{it.dataset_code}</span>
                            </td>
                          ) : (
                            <td className="col-actions">
                              <div style={{ display: 'flex', gap: 4 }}>
                                <button
                                  aria-label={`Sửa ${it.id}`}
                                  className="btn icon ghost"
                                  type="button"
                                  onClick={() => setEditing(it)}
                                >
                                  <PenIcon />
                                </button>
                                <button
                                  aria-label={`Xoá ${it.id}`}
                                  className="btn icon ghost"
                                  type="button"
                                  onClick={() => removeItem(it)}
                                >
                                  <TrashIcon />
                                </button>
                              </div>
                            </td>
                          )}
                        </tr>
                      )),
                    isSuite
                      ? 'Suite chưa có item — thêm bộ câu vào suite bằng nút sửa cạnh dropdown.'
                      : 'Chưa có item — bấm "Import JSONL" để nạp seed từ backend/datasets/golden_dataset.jsonl.',
                  )}
                </tbody>
              </table>
            </div>
            {totalItems > 0 && (
              <div className="ds-detail-pager">
                <span className="muted">
                  Hiển thị <strong>{page * perPage + 1}–{Math.min((page + 1) * perPage, totalItems)}</strong>{' '}
                  / {totalItems} mục
                </span>
                <div style={{ flex: 1 }} />
                <label className="muted">
                  Mục / trang{' '}
                  <select
                    className="ds-select"
                    value={perPage}
                    onChange={(e) => {
                      setPerPage(Number(e.target.value));
                      setPage(0);
                    }}
                  >
                    {/* Trần 200 là do backend: limit có Query(le=200) */}
                    {[25, 50, 100, 200].map((n) => (
                      <option key={n} value={n}>
                        {n}
                      </option>
                    ))}
                  </select>
                </label>
                <button
                  aria-label="Trang trước"
                  className="icon-button"
                  disabled={page === 0}
                  type="button"
                  onClick={() => setPage((v) => Math.max(v - 1, 0))}
                >
                  ‹
                </button>
                <span className="muted" style={{ fontSize: 13 }}>
                  {page + 1} / {pageCount}
                </span>
                <button
                  aria-label="Trang sau"
                  className="icon-button"
                  disabled={page >= pageCount - 1}
                  type="button"
                  onClick={() => setPage((v) => Math.min(v + 1, pageCount - 1))}
                >
                  ›
                </button>
              </div>
            )}
          </div>
        </section>
      </div>
      <GoldenItemModal
        open={editing !== null}
        item={editing?.id ? editing : null}
        datasetCode={code}
        onClose={() => setEditing(null)}
        onDone={reloadAll}
      />
      <GoldenSuiteModal
        open={suiteModal !== null}
        suite={suiteModal?.code ? suiteModal : null}
        onClose={() => setSuiteModal(null)}
        onDone={() => {
          suitesQ.reload();
          if (isSuite) itemsQ.reload();
        }}
      />
    </div>
  );
}
