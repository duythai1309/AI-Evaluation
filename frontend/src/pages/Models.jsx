import { useEffect, useState } from 'react';
import PageHeader from '../components/PageHeader.jsx';
import ModelDrawer from '../components/ModelDrawer.jsx';
import TestModelModal from '../components/TestModelModal.jsx';
import { confirmDialog } from '../components/ConfirmDialog.jsx';
import { tableBody } from '../components/DataState.jsx';
import { PlusIcon, SearchIcon } from '../components/Icons.jsx';
import { api } from '../utils/api.js';
import { useApi } from '../hooks/useApi.js';
import { useAction } from '../hooks/useAction.js';
import { fmtDate } from '../utils/format.js';

export default function Models() {
  const q = useApi(api.models);
  const [search, setSearch] = useState('');
  const [drawer, setDrawer] = useState(null); // null | {model: null} (thêm) | {model} (sửa)
  const [testingFor, setTestingFor] = useState(null); // model đang mở modal test
  const { run, pending: busy } = useAction();

  useEffect(() => {
    const refresh = () => q.reload();
    window.addEventListener('assistant:model-result', refresh);
    return () => window.removeEventListener('assistant:model-result', refresh);
  }, [q.reload]);

  const filtered = q.data?.filter((m) => {
    if (!search) return true;
    return `${m.name} ${m.code} ${m.model_id}`.toLowerCase().includes(search.toLowerCase());
  });

  function toggleEnabled(model) {
    run(model.code, () => api.updateModel(model.code, { enabled: !model.enabled }), {
      success: `Đã ${model.enabled ? 'tắt' : 'bật'} model "${model.name}"`,
      error: 'Không đổi được trạng thái model',
      then: q.reload,
    });
  }

  async function remove(model) {
    if (!(await confirmDialog(`Xoá model "${model.name}"?`))) return;
    run(model.code, () => api.deleteModel(model.code), {
      success: `Đã xoá model "${model.name}"`,
      error: 'Không xoá được model',
      then: q.reload,
    });
  }

  return (
    <div className="page-shell ds-page-shell">
      <PageHeader
        eyebrow="Setup / LLM Models"
        title="LLM Models"
        description="Cấu hình LLM-as-judge. Owner/admin có thể thêm, sửa, bật/tắt và xoá model."
        actions={
          <button className="primary-button" type="button" onClick={() => setDrawer({ model: null })}>
            <PlusIcon />
            Thêm model
          </button>
        }
      />
      <ModelDrawer open={Boolean(drawer)} model={drawer?.model ?? null} onClose={() => setDrawer(null)} onSaved={q.reload} />
      {testingFor && (
        <TestModelModal model={testingFor} onClose={() => setTestingFor(null)} onDone={q.reload} />
      )}
      <section aria-labelledby="judge-model-list-title" className="workspace-panel ds-workbench-panel">
        <div className="panel-toolbar ds-panel-toolbar">
          <div>
            <h2 id="judge-model-list-title">Danh sách model chấm điểm</h2>
            <p>Provider, model ID, trạng thái key và kết quả kiểm tra gần nhất.</p>
          </div>
          <div className="member-panel-actions">
            <span className="member-role muted">{q.data ? `${q.data.length} models` : '… models'}</span>
          </div>
        </div>
        <div className="panel-search-bar ds-panel-toolbar ds-panel-toolbar-filters">
          <label className="search-field">
            Tìm model
            <div>
              <SearchIcon />
              <input placeholder="Tên, code hoặc model ID" type="search" value={search} onChange={(e) => setSearch(e.target.value)} />
            </div>
          </label>
        </div>
        <div className="table-shell ds-table-frame">
          <table className="ds-data-table">
            {/* table-layout:fixed KHÔNG đọc width đặt trên td — chỉ colgroup mới
                chia được cột. Thiếu colgroup thì 7 cột chia đều 159px: "Bật" chỉ
                có một checkbox vẫn chiếm đúng bằng "Model ID", nên model ID và
                kết quả test bị tràn đè sang ô bên cạnh. */}
            <colgroup>
              <col style={{ width: 175 }} />
              <col />
              <col style={{ width: 110 }} />
              <col style={{ width: 175 }} />
              <col style={{ width: 215 }} />
              <col style={{ width: 60 }} />
              <col style={{ width: 150 }} />
            </colgroup>
            <thead>
              <tr>
                <th scope="col">Name / Code</th>
                <th scope="col">Model ID</th>
                <th scope="col">Provider</th>
                <th scope="col">API key</th>
                <th scope="col">Last test</th>
                <th scope="col">Bật</th>
                <th scope="col">Actions</th>
              </tr>
            </thead>
            <tbody>
              {tableBody({ ...q, data: filtered }, 7, (models) =>
                models.map((m) => {
                  const lastTest =
                    m.last_test && m.last_test !== '-' ? `${m.last_test} · ${fmtDate(m.last_test_at)}` : '—';
                  return (
                  <tr key={m.code} data-review-state={m.enabled ? undefined : 'model-disabled-state'}>
                    <td className="cell-clip">
                      <button
                        className="link-button agent-name-link"
                        title={`Chỉnh sửa ${m.name}`}
                        type="button"
                        onClick={() => setDrawer({ model: m })}
                      >
                        <strong>{m.name}</strong>
                      </button>
                      <div className="mono-cell cell-clip" style={{ fontSize: '0.75rem', opacity: 0.6 }}>
                        {m.code}
                      </div>
                    </td>
                    <td className="mono-cell cell-clip" title={m.model_id}>{m.model_id}</td>
                    <td className="cell-clip" title={m.provider}>{m.provider}</td>
                    <td className="mono-cell cell-clip" style={{ fontSize: '0.8rem' }}>
                      {m.has_api_key ? '••••• đã cấu hình' : '—'}
                    </td>
                    <td className="mono-cell cell-clip" title={lastTest}>
                      {lastTest}
                    </td>
                    <td>
                      <input
                        aria-label={`${m.name} bật/tắt`}
                        type="checkbox"
                        checked={Boolean(m.enabled)}
                        disabled={busy === m.code}
                        onChange={() => toggleEnabled(m)}
                      />
                    </td>
                    <td>
                      <div className="member-actions" style={{ justifyContent: 'flex-start' }}>
                        {/* Trước đây chỉ mở được drawer sửa bằng cách bấm vào TÊN model —
                            không có dấu hiệu nào cho biết tên là thứ bấm được, nên thao
                            tác sửa gần như ẩn. Đặt hẳn một nút trong cột Actions. */}
                        {/* Trung tính, không đỏ: --primary và --destructive cùng là #e40014,
                            nên để mặc định thì Sửa/Test/Xoá đỏ như nhau và thao tác xoá
                            mất hết dấu hiệu cảnh báo. */}
                        <button
                          aria-label={`Sửa ${m.name}`}
                          className="link-button"
                          style={{ color: 'var(--foreground-secondary)' }}
                          type="button"
                          onClick={() => setDrawer({ model: m })}
                        >
                          Sửa
                        </button>
                        <button
                          aria-label={`Test ${m.name}`}
                          className="link-button"
                          style={{ color: 'var(--primary, #e7000b)', fontWeight: 700 }}
                          type="button"
                          onClick={() => setTestingFor(m)}
                        >
                          Test
                        </button>
                        {/* Vạch ngăn tách hành động phá huỷ khỏi hai hành động an toàn —
                            màu không phân biệt được thì khoảng cách phải làm việc đó. */}
                        <span
                          aria-hidden="true"
                          style={{
                            width: 1,
                            height: 12,
                            background: 'var(--border)',
                            margin: '0 2px',
                          }}
                        />
                        <button
                          aria-label={`Xoá ${m.name}`}
                          className="link-button danger"
                          type="button"
                          disabled={busy === m.code}
                          onClick={() => remove(m)}
                        >
                          Xoá
                        </button>
                      </div>
                    </td>
                  </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
