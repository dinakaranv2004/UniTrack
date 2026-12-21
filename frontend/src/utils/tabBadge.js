const TAB_IDENTITIES = {
  home: { title: "UniTrack", mark: "U", color: "#38bdf8" },
  search: { title: "Search · UniTrack", mark: "⌕", color: "#94a3b8" },
  movie: { title: "Movies · UniTrack", mark: "M", color: "#f59e0b" },
  series: { title: "TV Series · UniTrack", mark: "S", color: "#60a5fa" },
  anime: { title: "Anime · UniTrack", mark: "A", color: "#f472b6" },
  cartoon: { title: "Cartoons · UniTrack", mark: "C", color: "#34d399" },
  manga: { title: "Manga · UniTrack", mark: "漫", color: "#c084fc" },
  manhwa: { title: "Manhwa · UniTrack", mark: "한", color: "#fb7185" },
  song: { title: "Songs · UniTrack", mark: "♪", color: "#2dd4bf" },
};

export function syncTabIdentity(tabKey) {
  const identity = TAB_IDENTITIES[tabKey] || TAB_IDENTITIES.home;
  document.title = identity.title;

  let icon = document.querySelector('link[rel~="icon"]');
  if (!icon) {
    icon = document.createElement("link");
    icon.rel = "icon";
    document.head.appendChild(icon);
  }

  const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect width="64" height="64" rx="14" fill="#070a0f"/><text x="32" y="44" text-anchor="middle" font-family="Arial,sans-serif" font-size="38" font-weight="700" fill="${identity.color}">${identity.mark}</text></svg>`;
  icon.type = "image/svg+xml";
  icon.href = `data:image/svg+xml,${encodeURIComponent(svg)}`;
}
