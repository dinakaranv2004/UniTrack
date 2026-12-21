import { useEffect, useMemo, useState } from "react";
import { Star } from "lucide-react";
import { fetchCategoryFeed, fetchUpcoming } from "../api";
import MediaThumb from "./MediaThumb";

export default function RightRail({ entries, onImport, onEdit }) {
  const [tab, setTab] = useState("rated");
  const [retryUpcoming, setRetryUpcoming] = useState(0);
  const [retryTrending, setRetryTrending] = useState(0);
  const [upcomingState, setUpcomingState] = useState(null);
  const [trendingState, setTrendingState] = useState(null);
  const upcomingKey = `${tab}:${retryUpcoming}`;
  const currentUpcoming = upcomingState?.key === upcomingKey ? upcomingState : null;
  const upcoming = currentUpcoming?.items || [];
  const upcomingLoading = currentUpcoming === null;
  const upcomingError = currentUpcoming?.error || "";

  const ratedEntries = useMemo(
    () => entries
      .filter((entry) => entry.rating != null)
      .sort((a, b) => Number(b.rating) - Number(a.rating))
      .slice(0, 6),
    [entries]
  );

  useEffect(() => {
    const controller = new AbortController();
    const key = upcomingKey;
    fetchUpcoming({ limit: 15, signal: controller.signal })
      .then((items) => {
        if (!controller.signal.aborted) {
          setUpcomingState({ key, items: Array.isArray(items) ? items : [], error: "" });
        }
      })
      .catch((fetchError) => {
        if (!controller.signal.aborted) {
          setUpcomingState({ key, items: [], error: fetchError.message });
        }
      });
    return () => controller.abort();
  }, [tab, retryUpcoming, upcomingKey]);

  useEffect(() => {
    const controller = new AbortController();
    fetchCategoryFeed("movie", "trending", { page: 1, limit: 5, signal: controller.signal })
      .then((items) => {
        if (!controller.signal.aborted) {
          setTrendingState({
            items: Array.isArray(items) ? items : [],
            error: "",
          });
        }
      })
      .catch((fetchError) => {
        if (!controller.signal.aborted) {
          setTrendingState({ items: [], error: fetchError.message });
        }
      });
    return () => controller.abort();
  }, [retryTrending]);

  const trendingFallback = useMemo(() => {
    const knownRefs = new Set(
      entries.flatMap((entry) => (entry.external_refs || []).map((ref) => `${ref.provider}:${ref.external_id}`))
    );
    return (trendingState?.items || [])
      .filter((item) => !knownRefs.has(`${item.provider}:${item.external_id}`))
      .slice(0, Math.max(0, 3 - ratedEntries.length));
  }, [entries, ratedEntries.length, trendingState]);

  return (
    <aside className="space-y-4">
      <section className="rounded-2xl border border-slate-800 bg-[#0e131d] p-4">
        <div className="mb-3 flex items-center justify-between gap-2">
          <div className="flex rounded-lg border border-slate-800 bg-[#070a0f] p-1">
            {[
              ["rated", "Top Rated"],
              ["upcoming", "Upcoming"],
            ].map(([value, label]) => (
              <button
                type="button"
                key={value}
                onClick={() => setTab(value)}
                className={`rounded-md px-2.5 py-1.5 text-[11px] font-bold transition ${
                  tab === value ? "bg-sky-400/20 text-sky-300" : "text-slate-400 hover:text-white"
                }`}
              >
                {label}
              </button>
            ))}
          </div>
        </div>

        {tab === "rated" ? (
          <div className="space-y-2">
            {ratedEntries.map((item, index) => (
              <button
                type="button"
                key={item.id}
                onClick={() => onEdit(item)}
                className="flex w-full items-center gap-3 rounded-xl bg-slate-900/70 p-2 text-left transition hover:bg-slate-800"
              >
                <span className={`w-6 text-center text-xl font-black italic ${index === 0 ? "text-sky-400" : "text-slate-600"}`}>
                  {index + 1}
                </span>
                <span className="h-12 w-9 shrink-0 overflow-hidden rounded-md border border-slate-700">
                  <MediaThumb item={item} textSize="text-[8px]" />
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-xs font-bold">{item.title}</span>
                  <span className="mt-1 flex items-center gap-1 text-[11px] text-slate-400">
                    <Star size={11} className="text-amber-400" fill="currentColor" />
                    {Number(item.rating).toFixed(1)} · {item.media_type}
                  </span>
                </span>
              </button>
            ))}
            {ratedEntries.length < 3 && (
              <div className="mt-4 border-t border-slate-800 pt-3">
                <div className="mb-2 flex items-center justify-between">
                  <h3 className="text-[11px] font-extrabold uppercase tracking-wide text-slate-400">
                    Trending Now
                  </h3>
                  {trendingState?.error && (
                    <button
                      type="button"
                      onClick={() => setRetryTrending((count) => count + 1)}
                      className="text-[10px] font-bold text-sky-300 underline"
                    >
                      Retry
                    </button>
                  )}
                </div>
                {trendingState === null ? (
                  <p className="py-3 text-center text-xs text-slate-500">Loading popular picks...</p>
                ) : trendingState.error ? (
                  <p className="py-3 text-center text-xs text-rose-300">{trendingState.error}</p>
                ) : trendingFallback.length ? trendingFallback.map((item) => (
                  <div
                    key={`${item.provider}-${item.external_id}`}
                    className="flex items-center gap-2 rounded-xl bg-slate-900/70 p-2"
                  >
                    <div className="h-12 w-9 shrink-0 overflow-hidden rounded-md border border-slate-700">
                      <MediaThumb item={item} textSize="text-[8px]" />
                    </div>
                    <span className="min-w-0 flex-1 truncate text-xs font-bold">{item.title}</span>
                    <button
                      type="button"
                      onClick={() => onImport(item)}
                      className="shrink-0 rounded-md bg-sky-400/15 px-2 py-1.5 text-[10px] font-black text-sky-300 transition hover:bg-sky-400 hover:text-slate-950"
                      aria-label={`Import ${item.title}`}
                    >
                      + Import
                    </button>
                  </div>
                )) : (
                  <p className="py-3 text-center text-xs text-slate-500">No suggestions right now.</p>
                )}
              </div>
            )}
          </div>
        ) : (
          <div className="space-y-2">
            {upcomingError && (
              <div className="text-xs text-rose-300">
                <p>{upcomingError}</p>
                <button
                  type="button"
                  onClick={() => setRetryUpcoming((count) => count + 1)}
                  className="mt-1 font-bold underline"
                >
                  Retry
                </button>
              </div>
            )}
            {upcomingLoading ? (
              <div className="space-y-2">
                {Array.from({ length: 4 }, (_, index) => (
                  <div key={index} className="h-16 animate-pulse rounded-xl bg-slate-900/70" />
                ))}
              </div>
            ) : upcoming.length ? upcoming.slice(0, 8).map((item) => (
              <div key={`${item.provider}-${item.external_id}`} className="flex items-center gap-2 rounded-xl bg-slate-900/70 p-2">
                <div className="h-14 w-10 shrink-0 overflow-hidden rounded-md border border-slate-700">
                  <MediaThumb item={item} textSize="text-[8px]" />
                </div>
                <div className="min-w-0 flex-1">
                  <div className="truncate text-xs font-bold">{item.title}</div>
                  <div className="mt-1 flex flex-wrap gap-1 text-[10px] text-slate-400">
                    <span className="rounded bg-slate-800 px-1.5 py-0.5">{item.media_type}</span>
                    <span>{item.release_date || "Date TBA"}</span>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => onImport(item)}
                  className="shrink-0 rounded-md bg-sky-400/15 px-2 py-1.5 text-[10px] font-black text-sky-300 transition hover:bg-sky-400 hover:text-slate-950"
                  aria-label={`Import ${item.title}`}
                >
                  + Import
                </button>
              </div>
            )) : (
              <p className="py-6 text-center text-xs text-slate-500">No upcoming titles available.</p>
            )}
          </div>
        )}
      </section>
    </aside>
  );
}
