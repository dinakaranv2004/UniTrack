const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");
const TOKEN_KEY = "unitrack_jwt";

export const FEED_PATHS = {
  movie: "/api/external/movies/feed",
  series: "/api/external/series/feed",
  cartoon: "/api/external/cartoons/feed",
  anime: "/api/external/anime/feed",
  manga: "/api/external/manga/feed",
  manhwa: "/api/external/manhwa/feed",
  song: "/api/external/songs/feed",
};

export function getToken() {
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token) {
  if (token) localStorage.setItem(TOKEN_KEY, token);
  else localStorage.removeItem(TOKEN_KEY);
}

export async function apiFetch(path, options = {}) {
  const token = getToken();
  const headers = { ...(options.headers || {}) };
  if (token) headers.Authorization = `Bearer ${token}`;
  if (options.body && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }

  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  const url = `${API_BASE}${normalizedPath}`;
  const res = await fetch(url, { ...options, headers });
  const data = await res.json().catch(() => ({}));

  if (res.status === 401 && token && !normalizedPath.startsWith("/api/auth/login")) {
    setToken(null);
    window.dispatchEvent(new Event("unitrack:logout"));
    throw new Error("Session expired. Please sign in again.");
  }
  if (!res.ok) {
    throw new Error(data.detail || `Request failed (${res.status})`);
  }
  return data;
}

export function fetchCategoryFeed(category, kind, { page = 1, limit = 20, signal } = {}) {
  const path = FEED_PATHS[category];
  if (!path) {
    return Promise.reject(new Error(`Unsupported category feed: ${category}`));
  }
  const params = new URLSearchParams({
    kind,
    page: String(page),
    limit: String(limit),
  });
  return apiFetch(`${path}?${params}`, { signal });
}

export function fetchUpcoming({ limit = 15, signal } = {}) {
  return apiFetch(`/api/external/upcoming?limit=${encodeURIComponent(limit)}`, { signal });
}

export function getPosterUrl(item) {
  return (
    item?.cover_url ||
    item?.poster_url ||
    item?.backdrop_url ||
    item?.image_url ||
    item?.thumbnail_url ||
    item?.artwork_url ||
    null
  );
}