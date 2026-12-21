import { useEffect, useState } from "react";
import { motion } from "framer-motion";
import { apiFetch } from "../api";
import MediaThumb from "./MediaThumb";

const SEARCH_FILTERS = [
  ["All", ""],
  ["Movie", "movie"],
  ["Series", "series"],
  ["Anime", "anime"],
  ["Cartoon", "cartoon"],
  ["Manga", "manga"],
  ["Manhwa", "manhwa"],
  ["Comic", "comic"],
  ["Song", "song"],
];

function itemKey(item, index) {
  return `${item.provider || "media"}-${item.external_id || item.title || index}`;
}

export default function SearchView({ query, searchTrigger, onImport }) {
  const [filter, setFilter] = useState("");
  const [resultState, setResultState] = useState({ key: "", results: [], error: "" });
  const requestKey = `${searchTrigger}\u0000${query}\u0000${filter}`;
  const currentState = resultState.key === requestKey ? resultState : null;
  const results = currentState?.results || [];
  const loading = Boolean(query.trim()) && currentState === null;
  const error = currentState?.error || "";

  useEffect(() => {
    const trimmedQuery = query.trim();
    if (!trimmedQuery) return undefined;

    const controller = new AbortController();
    const params = new URLSearchParams({ q: trimmedQuery });
    if (filter) params.set("media_type", filter);

    apiFetch(`/api/external/search?${params}`, { signal: controller.signal })
      .then((data) => {
        if (!controller.signal.aborted) {
          setResultState({
            key: requestKey,
            results: Array.isArray(data) ? data : data.results || [],
            error: "",
          });
        }
      })
      .catch((fetchError) => {
        if (!controller.signal.aborted) {
          setResultState({ key: requestKey, results: [], error: fetchError.message });
        }
      })

    return () => controller.abort();
  }, [query, filter, searchTrigger, requestKey]);

  return (
    <motion.section
      key="search"
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, y: -8 }}
      className="min-w-0"
    >
      <div className="mb-4">
        <h1 className="text-xl font-extrabold">Search &amp; Import</h1>
        <p className="mt-1 text-xs text-slate-400">
          {query ? `Results for “${query}”` : "Search from the bar above to find something to add."}
        </p>
      </div>
      <div className="mb-5 flex gap-2 overflow-x-auto pb-2">
        {SEARCH_FILTERS.map(([label, value]) => (
          <button
            type="button"
            key={value || "all"}
            onClick={() => setFilter(value)}
            className={`shrink-0 rounded-full border px-3 py-1.5 text-xs font-bold transition ${
              filter === value
                ? "border-sky-400/50 bg-sky-400/15 text-sky-300"
                : "border-slate-800 bg-[#0e131d] text-slate-400 hover:border-slate-600 hover:text-white"
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {error && <p className="mb-3 text-sm text-rose-300">{error}</p>}
      {loading ? (
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 md:grid-cols-5 xl:grid-cols-6">
          {Array.from({ length: 12 }, (_, index) => (
            <div key={index} className="aspect-[2/3] animate-pulse rounded-xl border border-slate-800 bg-slate-900" />
          ))}
        </div>
      ) : results.length ? (
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 md:grid-cols-5 xl:grid-cols-6">
          {results.map((item, index) => (
            <motion.article
              key={itemKey(item, index)}
              initial={{ opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: Math.min(index * 0.02, 0.2) }}
              className="group min-w-0 cursor-pointer"
              onClick={() => onImport(item)}
            >
              <div className="relative aspect-[2/3] overflow-hidden rounded-xl border border-slate-800 bg-[#0e131d] transition group-hover:-translate-y-1 group-hover:border-sky-400/60">
                <MediaThumb item={item} />
                <div className="absolute inset-x-2 top-2 flex justify-between gap-1 text-[10px] font-bold">
                  <span className="truncate rounded bg-black/80 px-1.5 py-0.5 capitalize">{item.provider}</span>
                  <span className="shrink-0 rounded bg-black/80 px-1.5 py-0.5">{item.media_type}</span>
                </div>
                <div className="absolute inset-x-2 bottom-2 rounded-md bg-sky-400/90 py-1.5 text-center text-[11px] font-black text-slate-950 opacity-90 transition group-hover:bg-sky-300">
                  + Import to List
                </div>
              </div>
              <div className="mt-1.5 truncate text-xs font-bold">{item.title}</div>
              <div className="text-[11px] text-slate-400">
                {item.language || "Unknown"} {item.release_date ? `· ${item.release_date}` : ""}
              </div>
            </motion.article>
          ))}
        </div>
      ) : (
        <div className="rounded-xl border border-dashed border-slate-800 bg-[#0e131d] p-12 text-center text-sm text-slate-400">
          {query ? "No results for this filter." : "Type a title in the top search bar and press Enter."}
        </div>
      )}
    </motion.section>
  );
}
