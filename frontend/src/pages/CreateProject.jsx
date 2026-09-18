import { useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import PageHeader from '../components/PageHeader.jsx';
import { PlusIcon, ArrowLeftIcon, AlertTriangleIcon } from '../components/Icons.jsx';
import { api } from '../utils/api.js';
import { useApi } from '../hooks/useApi.js';
import { toast } from '../components/Toaster.jsx';

const OWNER_TEAMS = ['Legal Ops', 'AI Platform', 'Customer Support', 'Data & Analytics'];
const DESC_MAX = 500;

// Popup cảnh báo thiếu trường bắt buộc khi bấm Create mà chưa nhập tên
function MissingFieldModal({ onClose }) {
  return (
    <div className="modal-backdrop" role="presentation" onClick={(e) => e.target === e.currentTarget && onClose()}>
      <section aria-modal="true" className="prototype-modal" role="dialog" style={{ maxWidth: 400 }}>
        <div className="modal-header">
          <h2 style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <AlertTriangleIcon size={18} />
            Thiếu trường bắt buộc
          </h2>
          <p>Project name là trường bắt buộc — nhập tên project trước khi bấm Create.</p>
        </div>
        <div className="modal-footer">
          <button autoFocus className="primary-button" type="button" onClick={onClose}>
            Đã hiểu
          </button>
        </div>
      </section>
    </div>
  );
}

export default function CreateProject() {
  const navigate = useNavigate();
  const projectsQuery = useApi(api.projects);
  const [name, setName] = useState('');
  const [ownerTeam, setOwnerTeam] = useState(OWNER_TEAMS[0]);
  const [description, setDescription] = useState('');
  const [showMissing, setShowMissing] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);

  // Trùng tên (không phân biệt hoa thường) với project đã có quyền truy cập
  const duplicated = useMemo(() => {
    const n = name.trim().toLowerCase();
    if (!n) return false;
    return (projectsQuery.data ?? []).some((p) => p.name.trim().toLowerCase() === n);
  }, [name, projectsQuery.data]);

  async function submit(e) {
    e.preventDefault();
    if (!name.trim()) {
      setShowMissing(true);
      return;
    }
    setSaving(true);
    setError(null);
    try {
      await api.createProject({
        name: name.trim(),
        owner_team: ownerTeam,
        description: description.trim() || null,
      });
      toast.success(`Đã tạo project "${name.trim()}"`);
      navigate('/projects');
    } catch (err) {
      setError(err.message);
      setSaving(false);
    }
  }

  return (
    <div className="page-shell p4-page create-project-page">
      <PageHeader
        breadcrumbs={[{ label: "Workspace" }, { label: "Projects", to: "/projects" }]}
        title="Create project"
        subtitle="Tạo workspace mới cho một chu kỳ đánh giá AI nội bộ."
        actions={
          <button
            aria-label="Quay lại danh sách projects"
            className="ghost-button"
            type="button"
            onClick={() => navigate('/projects')}
          >
            <ArrowLeftIcon />
          </button>
        }
      />
      <section className="workspace-panel" aria-labelledby="project-details-title">
        <div className="panel-toolbar">
          <div>
            <h2 id="project-details-title">Project details</h2>
            <p>
              Nhập thông tin project — tên là trường bắt buộc, mô tả giúp phân biệt các project cùng
              domain.
            </p>
          </div>
        </div>
        <form className="create-project-grid" onSubmit={submit}>
          <div className="field-card">
            <label htmlFor="project-name">Project name</label>
            <input
              autoFocus
              className="ds-input"
              id="project-name"
              placeholder="Ví dụ: Law AI"
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
            {duplicated && (
              <p className="field-warning" role="alert">
                <AlertTriangleIcon />
                Tên project đã tồn tại hoặc quá khó phân biệt với project khác mà bạn có quyền truy cập.
              </p>
            )}
          </div>

          <div className="field-card">
            <label htmlFor="owner-team">Owner team</label>
            <select
              className="ds-select"
              id="owner-team"
              value={ownerTeam}
              onChange={(e) => setOwnerTeam(e.target.value)}
            >
              {OWNER_TEAMS.map((t) => (
                <option key={t} value={t}>
                  {t}
                </option>
              ))}
            </select>
            <p className="field-hint">Team chịu trách nhiệm vận hành project.</p>
          </div>

          <div className="field-card">
            <label htmlFor="project-desc">Mô tả (tuỳ chọn)</label>
            <textarea
              className="ds-input"
              id="project-desc"
              maxLength={DESC_MAX}
              placeholder="Mô tả mục tiêu và phạm vi đánh giá của project."
              rows={4}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
            />
            <p className="field-hint">
              Giúp phân biệt các project cùng tên hoặc cùng domain.{' '}
              <strong>
                {description.length}/{DESC_MAX}
              </strong>
            </p>
          </div>

          <div className="field-card">
            <h3 className="field-card-title">Creation preview</h3>
            <p className="field-hint" style={{ marginTop: 0 }}>
              Project mới sẽ xuất hiện trong danh sách Projects và có thể mở ngay sau khi dữ liệu hợp
              lệ.
            </p>
            {error && (
              <p className="field-warning" role="alert">
                <AlertTriangleIcon />
                {error}
              </p>
            )}
            <div className="field-card-actions">
              <button className="secondary-button" type="button" onClick={() => navigate('/projects')}>
                Hủy
              </button>
              <button className="primary-button" disabled={saving} type="submit">
                <PlusIcon />
                {saving ? 'Đang tạo…' : 'Create'}
              </button>
            </div>
          </div>
        </form>
      </section>
      {showMissing && <MissingFieldModal onClose={() => setShowMissing(false)} />}
    </div>
  );
}
