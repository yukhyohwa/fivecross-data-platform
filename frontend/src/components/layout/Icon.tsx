import type {ReactNode} from 'react';

const paths = {
  about: <><circle cx="12" cy="12" r="8.5"/><path d="M12 11v5m0-8h.01"/></>,
  query: <><rect x="3" y="4" width="18" height="16" rx="3"/><path d="m7 9 3 3-3 3m6 0h4"/></>,
  assets: <><path d="M4 19V5a2 2 0 0 1 2-2h13v14H6a2 2 0 0 0 0 4h13M8 7h7m-7 4h5"/></>,
  tasks: <><circle cx="12" cy="12" r="8.5"/><path d="M12 7.5v5l3 2"/></>,
  promotions: <><path d="M9 18h6m-5 3h4M8.4 14.9a6 6 0 1 1 7.2 0c-.4.3-.6.7-.6 1.1H9c0-.4-.2-.8-.6-1.1Z"/></>,
  sources: <><ellipse cx="12" cy="5.5" rx="7.5" ry="3"/><path d="M4.5 5.5v13c0 1.7 3.4 3 7.5 3s7.5-1.3 7.5-3v-13m-15 6.5c0 1.7 3.4 3 7.5 3s7.5-1.3 7.5-3"/></>,
  settings: <><path d="M4 6h8m4 0h4M4 12h3m4 0h9M4 18h11m4 0h1"/><circle cx="14" cy="6" r="2"/><circle cx="9" cy="12" r="2"/><circle cx="17" cy="18" r="2"/></>,
  sync: <><path d="M20 7v5h-5M4 17v-5h5"/><path d="M5.4 7.4a7.5 7.5 0 0 1 12.1-1.1L20 9M4 15l2.5 2.7a7.5 7.5 0 0 0 12.1-1.1"/></>,
  spark: <><path d="M10.5 3 12.4 8.6 18 10.5l-5.6 1.9L10.5 18l-1.9-5.6L3 10.5l5.6-1.9L10.5 3ZM18.5 14.5v6m-3-3h6M19 3v4m-2-2h4"/></>,
  result: <><rect x="3" y="4" width="18" height="16" rx="3"/><path d="M3 9.5h18M9 9.5V20"/></>,
  context: <><circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="3"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2"/></>,
  chat: <><path d="M21 11.5a8.5 8.5 0 0 1-8.5 8.5H4l1.8-3.7A8.5 8.5 0 1 1 21 11.5Z"/><path d="M9 12h6"/></>,
  plus: <path d="M12 5v14M5 12h14"/>,
  edit: <path d="m14 5 5 5M4 20l1-5L16 4a2 2 0 0 1 3 0l1 1a2 2 0 0 1 0 3L9 19l-5 1Z"/>,
  trash: <path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13m-8 4v5m4-5v5"/>,
  check: <path d="m5 12 4 4L19 6"/>,
  close: <path d="m6 6 12 12M18 6 6 18"/>,
  star: <path d="m12 3 2.7 5.5 6.1.9-4.4 4.3 1 6.1-5.4-2.9-5.4 2.9 1-6.1-4.4-4.3 6.1-.9L12 3Z"/>,
  evidence: <><path d="m12 3 9 5-9 5-9-5 9-5Zm-9 9 9 5 9-5m-18 4 9 5 9-5"/></>,
  arrowUp: <path d="M12 19V5m-6 6 6-6 6 6"/>,
  arrowRight: <path d="M5 12h14m-6-6 6 6-6 6"/>,
  activity: <path d="M3 12h4l3-6 4 12 3-6h4"/>,
  trend: <path d="m3 17 6-6 4 4 7-8m-6 0h6v6"/>,
  chevron: <path d="m10 6 6 6-6 6"/>,
  dashboard: <><rect x="3" y="3" width="8" height="10" rx="2"/><rect x="13" y="3" width="8" height="6" rx="2"/><rect x="13" y="11" width="8" height="10" rx="2"/><rect x="3" y="15" width="8" height="6" rx="2"/></>,
} satisfies Record<string, ReactNode>;

export type IconName = keyof typeof paths;

export default function Icon({name, size = 18}: {name: IconName; size?: number}) {
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor"
    strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">
    {paths[name]}
  </svg>;
}
