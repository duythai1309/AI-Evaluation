import { Link } from 'react-router-dom';
import PageHeader from '../components/PageHeader.jsx';
import { Icon } from '../components/Icons.jsx';
import { useProject } from '../context/ProjectContext.jsx';
import { fmtNumber } from '../utils/format.js';

// Link theo project đang mở — base = /projects/:slug
const hubLinks = (BASE) => [
  {
    to: `${BASE}/members`,
    title: 'Members',
    desc: 'Manage access and role boundaries.',
    icon: (
      <>
        <path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2" />
        <circle cx="9" cy="7" r="4" />
        <path d="M22 21v-2a4 4 0 0 0-3-3.87" />
        <path d="M16 3.13a4 4 0 0 1 0 7.75" />
      </>
    ),
  },
  {
    to: `${BASE}/setup/models`,
    title: 'LLM Models',
    desc: 'Configure judge providers and key test states.',
    icon: (
      <>
        <path d="M12 5a3 3 0 1 0-5.997.125 4 4 0 0 0-2.526 5.77 4 4 0 0 0 .556 6.588A4 4 0 1 0 12 18Z" />
        <path d="M9 13a4.5 4.5 0 0 0 3-4" />
        <path d="M12 13h4" />
        <path d="M12 18h6a2 2 0 0 1 2 2v1" />
        <path d="M12 8h8" />
        <path d="M16 8V5a2 2 0 0 1 2-2" />
      </>
    ),
  },
  {
    to: `${BASE}/runs/datasets`,
    title: 'Datasets',
    desc: 'Review uploaded JSONL and CSV datasets.',
    icon: (
      <>
        <ellipse cx="12" cy="5" rx="9" ry="3" />
        <path d="M3 5V19A9 3 0 0 0 21 19V5" />
        <path d="M3 12A9 3 0 0 0 21 12" />
      </>
    ),
  },
  {
    to: `${BASE}/runs`,
    title: 'Offline Eval',
    desc: 'Open scoring, reasoning, heatmaps and reports.',
    icon: (
      <>
        <path d="M12 16v5" />
        <path d="M16 14v7" />
        <path d="M20 10v11" />
        <path d="m22 3-8.646 8.646a.5.5 0 0 1-.708 0L9.354 8.354a.5.5 0 0 0-.707 0L2 15" />
        <path d="M4 18v3" />
        <path d="M8 14v7" />
      </>
    ),
  },
  {
    to: `${BASE}/production/setup`,
    title: 'Online Eval Setup',
    desc: 'Connect logs, sampling and schedule controls.',
    icon: (
      <>
        <line x1="21" x2="14" y1="4" y2="4" />
        <line x1="10" x2="3" y1="4" y2="4" />
        <line x1="21" x2="12" y1="12" y2="12" />
        <line x1="8" x2="3" y1="12" y2="12" />
        <line x1="21" x2="16" y1="20" y2="20" />
        <line x1="12" x2="3" y1="20" y2="20" />
        <line x1="14" x2="14" y1="2" y2="6" />
        <line x1="8" x2="8" y1="10" y2="14" />
        <line x1="16" x2="16" y1="18" y2="22" />
      </>
    ),
  },
];

export default function Overview() {
  const { slug, project, stats, loading } = useProject();
  const HUB_LINKS = hubLinks(`/projects/${slug}`);

  const metrics = [
    { label: 'Members', value: fmtNumber(stats?.members), helper: 'Active and invited' },
    { label: 'Models', value: fmtNumber(stats?.models), helper: 'Configured judges' },
    { label: 'Datasets', value: fmtNumber(stats?.datasets), helper: 'Available datasets' },
    {
      label: 'Average score',
      value: stats ? `${Math.round(Number(stats.average_score))}%` : '—',
      helper: 'Latest evaluation',
    },
  ];

  return (
    <div className="page-shell ds-page-shell setup-page">
      <PageHeader
        description="Các khu vực chính, quyền truy cập và hoạt động gần nhất của workspace."
        breadcrumbs={[{ label: 'Workspace' }]}
        title={project?.name ?? (loading ? 'Đang tải…' : slug)}
        subtitle={
          project?.description ??
          'Hub điều hướng cho workspace đang mở, tập trung vào cấu hình, runs và production evaluation.'
        }
      />
      <section className="workspace-panel ds-workbench-panel" aria-labelledby="workspace-overview-title">
        <div className="panel-toolbar ds-panel-toolbar">
          <div>
            <h2 id="workspace-overview-title">Workspace overview</h2>
          </div>
        </div>
        <div className="workspace-overview-grid">
          <div className="workspace-hub-grid settings-list">
            {HUB_LINKS.map((link) => (
              <Link className="workspace-hub-link settings-row" to={link.to} key={link.to}>
                <span className="workspace-hub-icon">
                  <Icon>{link.icon}</Icon>
                </span>
                <span className="workspace-hub-copy">
                  <strong>{link.title}</strong>
                  <span>{link.desc}</span>
                </span>
              </Link>
            ))}
          </div>
          <div>
            <div className="workspace-metric-grid">
              {metrics.map((m) => (
                <article className="metric-card" key={m.label}>
                  <p className="metric-card-label">{m.label}</p>
                  <p className="metric-card-value">{m.value}</p>
                  <p className="metric-card-helper">{m.helper}</p>
                </article>
              ))}
            </div>
            <p className="workspace-meta-note">Project đã tạo được xem là active.</p>
          </div>
        </div>
      </section>
    </div>
  );
}
