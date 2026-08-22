import { useEffect, useState } from 'react';
import PageHeader from '../components/PageHeader.jsx';
import AddEndpointDrawer from '../components/AddEndpointDrawer.jsx';
import TestEndpointModal from '../components/TestEndpointModal.jsx';
import { confirmDialog } from '../components/ConfirmDialog.jsx';
import { tableBody } from '../components/DataState.jsx';
import { PlusIcon } from '../components/Icons.jsx';
import { api } from '../utils/api.js';
import { useApi } from '../hooks/useApi.js';
import { useAction } from '../hooks/useAction.js';

export default function Connectors() {
  const q = useApi(api.connectors);
  const [testingFor, setTestingFor] = useState(null); // connector đang mở modal test
  const [showAdd, setShowAdd] = useState(false);
  const [editing, setEditing] = useState(null); // connector đang mở drawer Edit endpoint
  const { run, pending: deleting } = useAction();

  useEffect(() => {
    const refresh = () => q.reload();
    window.addEventListener('assistant:connector-result', refresh);
    return () => window.removeEventListener('assistant:connector-result', refresh);
  }, [q.reload]);

  async function remove(connector) {
    if (!(await confirmDialog(`Xoá endpoint "${connector.name}"?`))) return;
    run(connector.id, () => api.deleteConnector(connector.id), {
      success: `Đã xoá endpoint "${connector.name}"`,
      error: 'Không xoá được endpoint',
      then: q.reload,
    });
  }

  const active = q.data?.filter((c) => c.status === 'connected').length ?? 0;

  return (
    <div className="page-shell ds-page-shell">
      <PageHeader
        eyebrow="Setup / Connectors"
        title="Connectors"
        description="Cấu hình endpoint dùng để generate output và synthetic data. Judge model vẫn nằm ở tab LLM Models riêng."
        actions={
          <button className="primary-button" type="button" onClick={() => setShowAdd(true)}>
            <PlusIcon />
            Add endpoint
          </button>
        }
      />
      <section className="workspace-panel ds-workbench-panel">
        <div className="panel-toolbar ds-panel-toolbar">
          <p>Endpoint và readiness. Body, auth, headers và mapping nằm trong chi tiết endpoint.</p>
          <div className="member-panel-actions">
            <span className="member-role muted">{q.data ? `${q.data.length} endpoints` : '…'}</span>
          </div>
        </div>
        <div className="panel-search-bar ds-panel-toolbar ds-panel-toolbar-filters">
          <span className="member-role muted">Tất cả custom endpoints</span>
          <span className="member-role muted">{active} active</span>
          <span className="member-role muted">{(q.data?.length ?? 0) - active} invalid</span>
        </div>
        <div className="table-shell ds-table-frame">
          <table className="agent-table ds-data-table">
            {/* table-layout:fixed KHÔNG đọc width đặt trên td — chỉ colgroup mới chia
                được cột (cùng lý do đã ghi ở bảng LLM Models). Endpoint để co giãn vì
                URL là thứ dài nhất; các cột còn lại chốt px theo nội dung thật. */}
            <colgroup>
              <col style={{ width: 220 }} />
              <col />
              <col style={{ width: 90 }} />
              <col style={{ width: 120 }} />
              <col style={{ width: 160 }} />
              <col style={{ width: 150 }} />
            </colgroup>
            <thead>
              <tr>
                <th scope="col">Endpoint Name</th>
                <th scope="col">Endpoint</th>
                <th scope="col">Method</th>
                <th scope="col">Status</th>
                <th scope="col">Last test</th>
                <th scope="col">Actions</th>
              </tr>
            </thead>
            <tbody>
              {tableBody(q, 6, (connectors) =>
                connectors.map((c) => {
                  const healthy = c.status === 'connected';
                  return (
                    <tr key={c.id}>
                      <td className="cell-clip">
                        <button
                          className="link-button agent-name-link"
                          title={`Chỉnh sửa ${c.name}`}
                          type="button"
                          onClick={() => setEditing(c)}
                        >
                          <strong>{c.name}</strong>
                        </button>
                      </td>
                      {/* Ô bị cắt bằng ellipsis nên phải có tooltip, không thì URL dài
                          coi như mất luôn phần đuôi (chính chỗ phân biệt các endpoint). */}
                      <td className="mono-cell cell-clip" title={c.endpoint || undefined}>
                        {c.endpoint || '—'}
                      </td>
                      <td className="mono-cell cell-clip">{c.method}</td>
                      <td>
                        <span className={`status-toggle ${healthy ? 'is-active' : 'is-error'}`}>
                          {healthy ? 'Healthy' : 'Unhealthy'}
                        </span>
                      </td>
                      <td className="mono-cell cell-clip" title={c.last_test ?? undefined}>
                        {c.last_test ?? '—'}
                      </td>
                      <td>
                        <div className="member-actions">
                          {/* Trước đây chỉ mở được drawer sửa bằng cách bấm vào TÊN endpoint —
                              tên không có dấu hiệu nào cho biết là thứ bấm được, nên thao tác
                              sửa gần như ẩn. Màu trung tính, không đỏ: --primary và
                              --destructive cùng là #e40014, để mặc định thì cả ba nút đỏ như
                              nhau và thao tác xoá mất hết dấu hiệu cảnh báo. */}
                          <button
                            aria-label={`Sửa ${c.name}`}
                            className="link-button"
                            style={{ color: 'var(--foreground-secondary)' }}
                            type="button"
                            onClick={() => setEditing(c)}
                          >
                            Sửa
                          </button>
                          <button
                            aria-label={`Test ${c.name}`}
                            className="link-button"
                            style={{ color: 'var(--primary, #e7000b)', fontWeight: 700 }}
                            type="button"
                            onClick={() => setTestingFor(c)}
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
                            aria-label={`Xoá ${c.name}`}
                            className="link-button danger"
                            type="button"
                            disabled={deleting === c.id}
                            onClick={() => remove(c)}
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
        <p className="readiness-note">Member role sees this list but cannot create, edit or test endpoints.</p>
      </section>
      <AddEndpointDrawer open={showAdd} onClose={() => setShowAdd(false)} onCreated={q.reload} />
      <AddEndpointDrawer
        open={Boolean(editing)}
        connector={editing}
        onClose={() => setEditing(null)}
        onCreated={q.reload}
      />
      {testingFor && (
        <TestEndpointModal
          connector={testingFor}
          onClose={() => setTestingFor(null)}
          onDone={q.reload}
        />
      )}
    </div>
  );
}
