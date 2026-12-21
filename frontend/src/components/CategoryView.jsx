import { useEffect, useMemo, useState } from "react";
import { motion } from "framer-motion";
import { ArrowRight, Plus, Star } from "lucide-react";
import { fetchCategoryFeed, getPosterUrl } from "../api";
import MediaThumb from "./MediaThumb";

const AIRING_PAGE_SIZE = 12;

const CATEGORY_LABELS = {
  movie: "Movies",
  series: "TV Series",
  anime: "Anime",
  cartoon: "Cartoons",
  manga: "Manga",
  manhwa: "Manhwa",
  song: "Songs",
};

function trackedEntry(candidate, entries) {
  const refs = candidate.external_refs?.length
    ? candidate.external_refs
    : candidate.provider && candidate.external_id
      ? [{ provider: candidate.provider, external_id: candidate.external_id }]
      : [];
  return entries.find((entry) =>
    entry.external_refs?.some((entryRef) =>
      refs.some((ref) =>
        ref.provider === entryRef.provider &&
        String(ref.external_id) === String(entryRef.external_id)
      )
    )
  );
}

function candidateKey(item) {
  return `${item.provider || "media"}-${item.external_id || item.title}`;
}

export default function CategoryView({ category, entries, onImport, onProgress }) {
  const [feedData, setFeedData] = useState(null);
  const [heroSelection, setHeroSelection] = useState({ category: null, index: 0 });
  const [rankLimit, setRankLimit] = useState(10);
  const [retryCount, setRetryCount] = useState(0);
  const [loadingMore, setLoadingMore] = useState(false);
  const [loadMoreError, setLoadMoreError] = useState("");

  const requestKey = `${category}:${rankLimit}:${retryCount}`;
  const currentFeed = feedData?.key === requestKey ? feedData : null;
  const trending = currentFeed?.trending || [];
  const airing = currentFeed?.airing || [];
  const airingPage = currentFeed?.page || 1;
  const hasMore = currentFeed?.hasMore || false;
  const trendingLoading = currentFeed === null;
  const airingLoading = currentFeed === null;
  const trendingError = currentFeed?.trendingError || "";
  const airingError = currentFeed?.airingError || "";
  const rankings = trending;

  const categoryEntries = useMemo(
    () => {
      const strictMatches = entries.filter((entry) => entry.media_type?.toLowerCase() === category);
      if (category === "anime" && strictMatches.length === 0) {
        return entries.filter((entry) => ["anime", "cartoon"].includes(entry.media_type?.toLowerCase()));
      }
      return strictMatches;
    },
    [entries, category]
  );
  const activeHeroIndex = heroSelection.category === category ? heroSelection.index : 0;
  const currentHero = trending.length ? trending[activeHeroIndex % trending.length] : null;

  useEffect(() => {
    const controller = new AbortController();
    const key = requestKey;
    Promise.allSettled([
      fetchCategoryFeed(category, "trending", {
        page: 1,
        limit: rankLimit,
        signal: controller.signal,
      }),
      fetchCategoryFeed(category, "airing", {
        page: 1,
        limit: AIRING_PAGE_SIZE,
        signal: controller.signal,
      }),
    ]).then(([trendingResult, airingResult]) => {
      if (controller.signal.aborted) return;
      const firstPage = airingResult.status === "fulfilled" && Array.isArray(airingResult.value)
        ? airingResult.value
        : [];
      setFeedData({
        key,
        trending: trendingResult.status === "fulfilled" && Array.isArray(trendingResult.value)
          ? trendingResult.value
          : [],
        airing: firstPage,
        page: 1,
        hasMore: firstPage.length >= AIRING_PAGE_SIZE,
        trendingError: trendingResult.status === "rejected" ? trendingResult.reason.message : "",
        airingError: airingResult.status === "rejected" ? airingResult.reason.message : "",
      });
    });

    return () => controller.abort();
  }, [category, rankLimit, requestKey, retryCount]);

  useEffect(() => {
    if (trending.length < 2) return undefined;
    const timer = window.setInterval(
      () => setHeroSelection((selection) => {
        const index = selection.category === category ? selection.index : 0;
        return { category, index: (index + 1) % trending.length };
      }),
      6500
    );
    return () => window.clearInterval(timer);
  }, [category, trending.length]);

  const loadMore = async () => {
    const nextPage = airingPage + 1;
    setLoadingMore(true);
    setLoadMoreError("");
    try {
      const items = await fetchCategoryFeed(category, "airing", {
        page: nextPage,
        limit: AIRING_PAGE_SIZE,
      });
      const nextItems = Array.isArray(items) ? items : [];
      const known = new Set(airing.map(candidateKey));
      const uniqueItems = nextItems.filter((item) => !known.has(candidateKey(item)));
      setFeedData((current) => {
        if (current?.key !== requestKey) return current;
        return {
          ...current,
          airing: [...current.airing, ...uniqueItems],
          page: nextPage,
          hasMore: nextItems.length >= AIRING_PAGE_SIZE && uniqueItems.length > 0,
        };
      });
    } catch (fetchError) {
      setLoadMoreError(fetchError.message);
    } finally {
      setLoadingMore(false);
    }
  };

  const quickAction = (candidate) => {
    const entry = trackedEntry(candidate, entries);
    if (entry) onProgress(entry.id);
    else onImport(candidate);
  };

  const renderFeedCard = (item, index) => (
    <motion.article
      key={candidateKey(item)}
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ delay: Math.min(index * 0.025, 0.2) }}
      className="group min-w-0"
    >
      <div className="relative aspect-[2/3] overflow-hidden rounded-xl border border-slate-800 bg-[#0e131d] transition group-hover:-translate-y-1 group-hover:border-sky-400/60">
        <MediaThumb item={item} />
        <span className="absolute left-2 top-2 rounded bg-black/80 px-1.5 py-0.5 text-[10px] font-bold text-slate-200">
          {item.media_type}
        </span>
        <button
          type="button"
          onClick={() => quickAction(item)}
          className="absolute inset-x-2 bottom-2 flex items-center justify-center gap-1 rounded-md bg-sky-400/95 py-2 text-[11px] font-black text-slate-950 opacity-90 transition hover:bg-sky-300 group-hover:opacity-100"
        >
          <Plus size={13} /> {trackedEntry(item, entries) ? "Progress +1" : "Import"}
        </button>
      </div>
      <div className="mt-1.5 truncate text-xs font-bold">{item.title}</div>
      <div className="flex items-center justify-between gap-2 text-[11px] text-slate-400">
        <span className="truncate">{item.release_date || item.language || "Coming soon"}</span>
        {item.rating != null && (
          <span className="inline-flex shrink-0 items-center gap-1 text-amber-400">
            <Star size={10} fill="currentColor" /> {Number(item.rating).toFixed(1)}
          </span>
        )}
      </div>
    </motion.article>
  );

  const heroBackground = currentHero?.backdrop_url || getPosterUrl(currentHero);
  const label = CATEGORY_LABELS[category] || category;

  return (
    <motion.section
      key={category}
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, y: -8 }}
      transition={{ duration: 0.2 }}
      className="min-w-0 space-y-7"
    >
      <section className="relative flex min-h-[300px] items-end overflow-hidden rounded-2xl border border-slate-800 bg-[#0e131d]">
        {heroBackground && (
          <motion.img
            key={currentHero?.external_id || currentHero?.title}
            src={heroBackground}
            alt=""
            loading="lazy"
            initial={{ opacity: 0, scale: 1.03 }}
            animate={{ opacity: 0.45, scale: 1 }}
            className="absolute inset-0 h-full w-full object-cover"
          />
        )}
        <div className="absolute inset-0 bg-gradient-to-r from-[#070a0f] via-[#070a0f]/75 to-transparent" />
        <div className="absolute inset-0 bg-gradient-to-t from-[#070a0f] via-transparent to-transparent" />
        <div className="relative z-10 max-w-2xl p-6 sm:p-8">
          <div className="mb-3 flex items-center gap-2 text-[11px] font-bold uppercase tracking-wider">
            <span className="rounded border border-sky-400/30 bg-black/50 px-2 py-1 text-sky-300">{label}</span>
            {currentHero?.rating != null && (
              <span className="inline-flex items-center gap-1 rounded border border-amber-400/30 bg-black/50 px-2 py-1 text-amber-300">
                <Star size={12} fill="currentColor" /> {Number(currentHero.rating).toFixed(1)}
              </span>
            )}
          </div>
          <h1 className="text-3xl font-black uppercase tracking-tight sm:text-5xl">
            {currentHero?.title || `Trending ${label}`}
          </h1>
          <p className="mt-2 line-clamp-2 max-w-xl text-sm text-slate-300">
            {currentHero?.overview || currentHero?.release_date || `Explore trending ${label.toLowerCase()} and update your personal watchlist.`}
          </p>
          {currentHero && (
            <button
              type="button"
              onClick={() => quickAction(currentHero)}
              className="mt-5 inline-flex items-center gap-2 rounded-sm bg-sky-400 px-6 py-2.5 text-xs font-black uppercase tracking-wider text-slate-950 transition hover:bg-sky-300 [clip-path:polygon(0_0,100%_0,92%_100%,0_100%)]"
            >
              <Plus size={15} />
              {trackedEntry(currentHero, entries) ? "+1 Progress" : "Quick Import"}
            </button>
          )}
        </div>
        {trending.length > 1 && (
          <div className="absolute bottom-5 right-6 z-10 flex gap-1.5">
            {trending.slice(0, 8).map((item, index) => (
              <button
                type="button"
                key={candidateKey(item)}
                onClick={() => setHeroSelection({ category, index })}
                aria-label={`Show trending item ${index + 1}`}
                className={`h-1.5 rounded-full transition-all ${
                  index === activeHeroIndex ? "w-6 bg-sky-400" : "w-2 bg-white/30 hover:bg-white/60"
                }`}
              />
            ))}
          </div>
        )}
      </section>

      <section>
        <div className="mb-3 flex items-center justify-between">
          <div>
            <h2 className="text-lg font-extrabold">Currently Watching / My Watchlist</h2>
            <p className="text-xs text-slate-400">Your personal {label.toLowerCase()} entries</p>
          </div>
          <span className="text-xs font-bold text-slate-500">{categoryEntries.length} titles</span>
        </div>
        {categoryEntries.length ? (
          <div className="flex gap-3 overflow-x-auto pb-2">
            {categoryEntries.map((item) => {
              const percent = item.total_units > 0
                ? Math.min(100, Math.round((item.progress / item.total_units) * 100))
                : 0;
              return (
                <article
                  key={item.id}
                  className="group w-60 shrink-0 overflow-hidden rounded-xl border border-slate-800 bg-[#0e131d] transition hover:border-sky-400/50"
                >
                  <div className="relative aspect-video overflow-hidden">
                    <MediaThumb item={item} />
                    <button
                      type="button"
                      onClick={() => onProgress(item.id)}
                      className="absolute inset-0 flex items-center justify-center bg-black/55 opacity-0 transition group-hover:opacity-100"
                      aria-label={`Add progress to ${item.title}`}
                    >
                      <span className="rounded-lg bg-sky-400 px-3 py-1.5 text-xs font-black text-slate-950">+1</span>
                    </button>
                  </div>
                  <div className="h-1 bg-slate-800">
                    <div className="h-full bg-sky-400 transition-all" style={{ width: `${percent}%` }} />
                  </div>
                  <div className="flex items-center justify-between gap-2 px-3 py-2">
                    <span className="truncate text-xs font-bold">{item.title}</span>
                    <span className="shrink-0 text-[10px] text-slate-400">
                      {item.progress}{item.total_units ? `/${item.total_units}` : ""} {item.unit_label}
                    </span>
                  </div>
                </article>
              );
            })}
          </div>
        ) : (
          <div className="rounded-xl border border-dashed border-slate-800 bg-[#0e131d] p-6 text-center text-sm text-slate-400">
            Nothing in this category yet. Import a trending {label.toLowerCase()} below to get started.
          </div>
        )}
      </section>

      <section>
        <div className="mb-3 flex items-end justify-between gap-3">
          <div>
            <h2 className="text-lg font-extrabold">Currently Released / Airing</h2>
            <p className="text-xs text-slate-400">Fresh picks for {label.toLowerCase()}</p>
          </div>
        </div>
        {airingError && (
          <div className="mb-3 flex flex-wrap items-center gap-3 text-sm text-rose-300">
            <span>{airingError}</span>
            <button type="button" onClick={() => setRetryCount((count) => count + 1)} className="font-bold underline">
              Retry
            </button>
          </div>
        )}
        {airingLoading ? (
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-4">
            {Array.from({ length: 4 }, (_, index) => (
              <div key={index} className="aspect-[2/3] animate-pulse rounded-xl border border-slate-800 bg-slate-900" />
            ))}
          </div>
        ) : airing.length ? (
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-4">
            {airing.map(renderFeedCard)}
          </div>
        ) : (
          <div className="rounded-xl border border-dashed border-slate-800 bg-[#0e131d] p-7 text-center text-sm text-slate-400">
            No airing feed is available for this category right now.
          </div>
        )}
        {hasMore && (
          <button
            type="button"
            onClick={loadMore}
            disabled={loadingMore}
            className="mx-auto mt-4 inline-flex items-center gap-2 rounded-lg border border-slate-700 px-4 py-2 text-xs font-bold text-slate-300 transition hover:border-sky-400/50 hover:text-sky-300 disabled:opacity-50"
          >
            {loadingMore ? "Loading..." : "Show More"} <ArrowRight size={14} />
          </button>
        )}
        {loadMoreError && (
          <div className="mt-3 text-center text-xs text-rose-300">
            {loadMoreError}{" "}
            <button type="button" onClick={loadMore} className="font-bold underline">Retry</button>
          </div>
        )}
      </section>

      <section>
        <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-extrabold">Top {rankLimit} {label}</h2>
            <p className="text-xs text-slate-400">
              Ranked by {["anime", "manga", "manhwa"].includes(category) ? "AniList trending" : category === "song" ? "iTunes / MusicBrainz search" : "TMDB popularity"}
            </p>
          </div>
          <div className="flex rounded-lg border border-slate-800 bg-[#0e131d] p-1">
            {[10, 20].map((limit) => (
              <button
                type="button"
                key={limit}
                onClick={() => setRankLimit(limit)}
                className={`rounded-md px-3 py-1 text-xs font-bold transition ${
                  rankLimit === limit ? "bg-sky-400 text-slate-950" : "text-slate-400 hover:text-white"
                }`}
              >
                Top {limit}
              </button>
            ))}
          </div>
        </div>
        {trendingError && (
          <div className="mb-3 flex flex-wrap items-center gap-3 text-sm text-rose-300">
            <span>{trendingError}</span>
            <button type="button" onClick={() => setRetryCount((count) => count + 1)} className="font-bold underline">
              Retry
            </button>
          </div>
        )}
        {trendingLoading ? (
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-5">
            {Array.from({ length: Math.min(rankLimit, 5) }, (_, index) => (
              <div key={index} className="aspect-[2/3] animate-pulse rounded-xl border border-slate-800 bg-slate-900" />
            ))}
          </div>
        ) : rankings.length ? (
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-5">
            {rankings.slice(0, rankLimit).map((item, index) => (
              <div key={candidateKey(item)} className="relative">
                <span className="absolute -left-1 -top-2 z-10 text-2xl font-black italic text-sky-300 drop-shadow">
                  {index + 1}
                </span>
                {renderFeedCard(item, index)}
              </div>
            ))}
          </div>
        ) : (
          <div className="rounded-xl border border-dashed border-slate-800 bg-[#0e131d] p-6 text-center text-sm text-slate-400">
            {`No trending ${label.toLowerCase()} available.`}
          </div>
        )}
      </section>
    </motion.section>
  );
}
