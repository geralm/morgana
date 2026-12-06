/** Small line icons for the side menu (DL-118), drawn inline so no icon library is needed. */
export type MenuIconName = "chat" | "dashboard" | "catalog" | "review" | "unprocessed" | "settings" | "logout" | "menu" | "close";

const PATHS: Record<MenuIconName, string> = {
  chat: "M4 5h16v11H8l-4 4z",
  dashboard: "M4 4h7v7H4zM13 4h7v4h-7zM13 10h7v10h-7zM4 13h7v7H4z",
  catalog: "M3 12V4h8l10 10-8 8zM7.5 8.5v.5",
  review: "M5 4h14v16H5zM8 9l2 2 4-4M8 15h8",
  unprocessed: "M12 3l9 16H3zM12 10v4M12 17v.5",
  settings: "M12 8a4 4 0 100 8 4 4 0 000-8zM12 2v3M12 19v3M2 12h3M19 12h3M5 5l2 2M17 17l2 2M5 19l2-2M17 7l2-2",
  logout: "M10 4H5v16h5M14 8l4 4-4 4M18 12H9",
  menu: "M4 6h16M4 12h16M4 18h16",
  close: "M6 6l12 12M18 6L6 18",
};

export function MenuIcon({ name }: { name: MenuIconName }) {
  return (
    <svg className="menu-icon" viewBox="0 0 24 24" width="22" height="22" aria-hidden="true" fill="none"
      stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <path d={PATHS[name]} />
    </svg>
  );
}
