// Icon lucide inline dùng chung (giữ đúng markup gốc của bản clone).
export const Icon = ({ size = 16, children, className }) => (
  <svg
    xmlns="http://www.w3.org/2000/svg"
    width={size}
    height={size}
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    strokeWidth="2"
    strokeLinecap="round"
    strokeLinejoin="round"
    className={className}
    aria-hidden="true"
  >
    {children}
  </svg>
);

export const PlusIcon = ({ size }) => (
  <Icon size={size}>
    <path d="M5 12h14" />
    <path d="M12 5v14" />
  </Icon>
);

export const SearchIcon = ({ size = 16 }) => (
  <Icon size={size}>
    <circle cx="11" cy="11" r="8" />
    <path d="m21 21-4.3-4.3" />
  </Icon>
);

export const ChevronDownIcon = ({ size = 14 }) => (
  <Icon size={size} className="ico">
    <path d="m6 9 6 6 6-6" />
  </Icon>
);

export const EllipsisIcon = ({ size = 16 }) => (
  <Icon size={size} className="ico">
    <circle cx="12" cy="12" r="1" />
    <circle cx="19" cy="12" r="1" />
    <circle cx="5" cy="12" r="1" />
  </Icon>
);

export const PenIcon = ({ size = 14 }) => (
  <Icon size={size}>
    <path d="M12 20h9" />
    <path d="M16.376 3.622a1 1 0 0 1 3.002 3.002L7.368 18.635a2 2 0 0 1-.855.506l-2.872.838a.5.5 0 0 1-.62-.62l.838-2.872a2 2 0 0 1 .506-.854z" />
  </Icon>
);

export const TrashIcon = ({ size = 14 }) => (
  <Icon size={size}>
    <path d="M3 6h18" />
    <path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6" />
    <path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2" />
    <line x1="10" x2="10" y1="11" y2="17" />
    <line x1="14" x2="14" y1="11" y2="17" />
  </Icon>
);

export const CopyIcon = ({ size = 14 }) => (
  <Icon size={size}>
    <rect width="14" height="14" x="8" y="8" rx="2" ry="2" />
    <path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2" />
  </Icon>
);

export const UserPlusIcon = ({ size = 16 }) => (
  <Icon size={size}>
    <path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2" />
    <circle cx="9" cy="7" r="4" />
    <line x1="19" x2="19" y1="8" y2="14" />
    <line x1="22" x2="16" y1="11" y2="11" />
  </Icon>
);

export const ArrowRightIcon = ({ size = 16 }) => (
  <Icon size={size}>
    <path d="M5 12h14" />
    <path d="m12 5 7 7-7 7" />
  </Icon>
);

export const ArrowLeftIcon = ({ size = 16 }) => (
  <Icon size={size}>
    <path d="M19 12H5" />
    <path d="m12 19-7-7 7-7" />
  </Icon>
);

export const AlertTriangleIcon = ({ size = 14 }) => (
  <Icon size={size}>
    <path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3" />
    <path d="M12 9v4" />
    <path d="M12 17h.01" />
  </Icon>
);

export const ActivityIcon = ({ size = 15 }) => (
  <Icon size={size}>
    <path d="M22 12h-2.48a2 2 0 0 0-1.93 1.46l-2.35 8.36a.25.25 0 0 1-.48 0L9.24 2.18a.25.25 0 0 0-.48 0l-2.35 8.36A2 2 0 0 1 4.49 12H2" />
  </Icon>
);

export const DownloadIcon = ({ size = 14 }) => (
  <Icon size={size}>
    <path d="M12 15V3" />
    <path d="m7 10 5 5 5-5" />
    <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
  </Icon>
);

export const FileTextIcon = ({ size = 14 }) => (
  <Icon size={size}>
    <path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z" />
    <path d="M14 2v5h6" />
    <path d="M9 13h6" />
    <path d="M9 17h4" />
  </Icon>
);

export const UploadCloudIcon = ({ size = 20 }) => (
  <Icon size={size}>
    <path d="M12 13v8" />
    <path d="m8 17 4-4 4 4" />
    <path d="M20.4 14.5A5 5 0 0 0 18 5.5a7 7 0 0 0-13.3 2A4.5 4.5 0 0 0 4 16.2" />
  </Icon>
);

export const PlayIcon = ({ size = 14 }) => (
  <Icon size={size}>
    <path d="m6 3 14 9-14 9V3z" />
  </Icon>
);

export const ColumnsIcon = ({ size = 14 }) => (
  <Icon size={size}>
    <rect width="18" height="18" x="3" y="3" rx="2" />
    <path d="M9 3v18" />
    <path d="M15 3v18" />
  </Icon>
);

export const ChevronLeftIcon = ({ size = 14 }) => (
  <Icon size={size}>
    <path d="m15 18-6-6 6-6" />
  </Icon>
);

export const ChevronRightIcon = ({ size = 14 }) => (
  <Icon size={size}>
    <path d="m9 18 6-6-6-6" />
  </Icon>
);
