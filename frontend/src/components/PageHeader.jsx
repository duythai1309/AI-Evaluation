import { Link } from 'react-router-dom';

// Header chung của mỗi trang — theo AppPage của Kiln:
//   breadcrumbs (14px xám) → h1 24px bold → subtitle 16px medium → description 14px light
//   + cụm action bên phải. Nội dung trang bắt đầu sau 32px.
//
// Props:
//   breadcrumbs: [{ label, to }]   — to bỏ trống thì chỉ hiện chữ
//   eyebrow: string                — cũ; nay render như breadcrumb 1 cấp (không link)
//   meta: node                     — badge/pill đứng cạnh tiêu đề (vd StatusPill)
//   title, subtitle, description, actions
export default function PageHeader({ breadcrumbs, eyebrow, title, subtitle, description, meta, actions }) {
  const crumbs = breadcrumbs?.length ? breadcrumbs : eyebrow ? [{ label: eyebrow }] : null;
  return (
    <header className="page-header">
      <div className="page-header-text">
        {crumbs && (
          <ol className="page-breadcrumbs">
            {crumbs.map((c, i) => (
              <li key={`${c.label}-${i}`}>{c.to ? <Link to={c.to}>{c.label}</Link> : c.label}</li>
            ))}
          </ol>
        )}
        {meta ? (
          <div className="page-title-row">
            <h1>{title}</h1>
            <div className="page-title-meta">{meta}</div>
          </div>
        ) : (
          <h1>{title}</h1>
        )}
        {subtitle && <p className="page-subtitle">{subtitle}</p>}
        {description && <p className="page-description">{description}</p>}
      </div>
      {actions && <div className="page-actions">{actions}</div>}
    </header>
  );
}
