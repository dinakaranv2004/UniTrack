export const DEFAULT_SIDEBAR_TABS = [
  { id: "home", label: "Home", path: "/home" },
  { id: "search", label: "Search & Import", path: "/search" },
  { id: "movie", label: "Movies", path: "/movies" },
  { id: "series", label: "TV Series", path: "/series" },
  { id: "anime", label: "Anime", path: "/anime" },
  { id: "cartoon", label: "Cartoons", path: "/cartoons" },
  { id: "manga", label: "Manga", path: "/manga" },
  { id: "manhwa", label: "Manhwa", path: "/manhwa" },
  { id: "song", label: "Songs", path: "/songs" },
];

const tabIds = new Set(DEFAULT_SIDEBAR_TABS.map((tab) => tab.id));
export const TAB_PATHS = Object.fromEntries(DEFAULT_SIDEBAR_TABS.map(({ id, path }) => [id, path]));
export const TAB_ID_BY_PATH = Object.fromEntries(DEFAULT_SIDEBAR_TABS.map(({ id, path }) => [path, id]));

function storageKey(userId) {
  return `unitrack_sidebar_order_${userId}`;
}

function normalizeOrder(order) {
  const existing = Array.isArray(order) ? order.filter((id) => tabIds.has(id)) : [];
  return [...new Set(existing), ...DEFAULT_SIDEBAR_TABS.map((tab) => tab.id).filter((id) => !existing.includes(id))];
}

export function loadSidebarOrder(userId) {
  const defaults = DEFAULT_SIDEBAR_TABS.map((tab) => tab.id);
  if (userId == null) return defaults;

  const saved = localStorage.getItem(storageKey(userId));
  if (!saved) return defaults;
  try {
    return normalizeOrder(JSON.parse(saved));
  } catch {
    return defaults;
  }
}

export function saveSidebarOrder(userId, order) {
  const normalized = normalizeOrder(order);
  if (userId != null) {
    localStorage.setItem(storageKey(userId), JSON.stringify(normalized));
  }
  return normalized;
}
