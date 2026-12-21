import { useEffect, useMemo, useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { Navigate, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import {
  Search,
  Plus,
  Star,
  Info,
  Trash2,
  X,
  Sparkles,
  Eye,
  EyeOff,
} from "lucide-react";
import { apiFetch, getPosterUrl, getToken, setToken } from "./api";
import CategoryView from "./components/CategoryView";
import MediaThumb from "./components/MediaThumb";
import RightRail from "./components/RightRail";
import SearchView from "./components/SearchView";
import Sidebar from "./components/Sidebar";
import { TAB_ID_BY_PATH, TAB_PATHS } from "./config/navTabs";
import { syncTabIdentity } from "./utils/tabBadge";

const TYPES = ["", "Anime", "Movie", "Series", "Cartoon", "Manga", "Song"];
const STATUSES = ["Plan to Consume", "In Progress", "Watching", "Completed", "On Hold", "Dropped"];

function CategoryPage({ category, entries, onImport, onProgress, onEdit }) {
  return (
    <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_290px]">
      <CategoryView
        category={category}
        entries={entries}
        onImport={onImport}
        onProgress={onProgress}
      />
      <RightRail entries={entries} onImport={onImport} onEdit={onEdit} />
    </div>
  );
}

export default function App() {
  const location = useLocation();
  const navigate = useNavigate();
  const [user, setUser] = useState(null);
  const [authMode, setAuthMode] = useState("login");
  const [authForm, setAuthForm] = useState({ display_name: "", email: "", password: "", invite_code: "" });
  const [showPassword, setShowPassword] = useState(false);
  const [authLoading, setAuthLoading] = useState(true);

  const view = TAB_ID_BY_PATH[location.pathname] || "home";
  const setView = (tab) => navigate(TAB_PATHS[tab] || "/home");
  const [entries, setEntries] = useState([]);
  const [heroIdx, setHeroIdx] = useState(0);
  const [typeFilter, setTypeFilter] = useState("");
  const [langFilter, setLangFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");

  const [searchQuery, setSearchQuery] = useState("");
  const [searchTrigger, setSearchTrigger] = useState(0);

  const [editing, setEditing] = useState(null);
  const [toast, setToast] = useState(null);

  const showToast = (message, isError = false) => {
    setToast({ message, isError });
    window.clearTimeout(window.__toastTimer);
    window.__toastTimer = window.setTimeout(() => setToast(null), 2800);
  };

  const loadMedia = async () => {
    try {
      const data = await apiFetch("/api/media");
      setEntries(data);
    } catch (err) {
      showToast(err.message, true);
    }
  };

  const bootstrap = async () => {
    if (!getToken()) {
      setUser(null);
      setAuthLoading(false);
      return;
    }
    try {
      const me = await apiFetch("/api/auth/me");
      setUser(me);
      await loadMedia();
    } catch {
      setToken(null);
      setUser(null);
    } finally {
      setAuthLoading(false);
    }
  };

  useEffect(() => {
    bootstrap();
    const onLogout = () => {
      setUser(null);
      setEntries([]);
    };
    window.addEventListener("unitrack:logout", onLogout);
    const onKey = (e) => {
      if (e.key === "/" && !["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName)) {
        e.preventDefault();
        document.getElementById("unitrack-search-input")?.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("unitrack:logout", onLogout);
      window.removeEventListener("keydown", onKey);
    };
  }, []);

  useEffect(() => {
    if (location.pathname === "/" || !TAB_ID_BY_PATH[location.pathname]) {
      navigate("/home", { replace: true });
    }
  }, [location.pathname, navigate]);

  useEffect(() => {
    syncTabIdentity(view);
  }, [view]);

  const heroCandidates = useMemo(() => {
    const active = entries.filter((e) => e.status === "In Progress" || e.status === "Watching");
    return (active.length ? active : entries).slice(0, 6);
  }, [entries]);

  const currentHero = heroCandidates[heroIdx] || heroCandidates[0] || null;

  const continueWatching = useMemo(
    () => entries.filter((e) => e.status === "In Progress" || e.status === "Watching").slice(0, 4),
    [entries]
  );

  const filteredLibrary = useMemo(() => {
    return entries.filter((e) => {
      if (typeFilter && e.media_type?.toLowerCase() !== typeFilter.toLowerCase()) return false;
      if (statusFilter && e.status !== statusFilter) return false;
      if (langFilter && !(e.language || "").toLowerCase().includes(langFilter)) return false;
      return true;
    });
  }, [entries, typeFilter, statusFilter, langFilter]);

  const handleAuthSubmit = async (e) => {
    e.preventDefault();
    try {
      const endpoint = authMode === "login" ? "/api/auth/login" : "/api/auth/register";
      const payload =
        authMode === "login"
          ? { email: authForm.email.trim(), password: authForm.password }
          : {
              display_name: authForm.display_name.trim(),
              email: authForm.email.trim(),
              password: authForm.password,
              invite_code: authForm.invite_code.trim() || null,
            };
      const res = await apiFetch(endpoint, { method: "POST", body: JSON.stringify(payload) });
      setToken(res.access_token);
      setUser(res.user);
      await loadMedia();
      showToast(authMode === "login" ? "Welcome back!" : "Account created!");
    } catch (err) {
      showToast(err.message, true);
    }
  };

  const handleLogout = () => {
    setToken(null);
    setUser(null);
    setEntries([]);
    setView("home");
  };

  const handleSearch = (e) => {
    e.preventDefault();
    const q = searchQuery.trim();
    if (!q) return;
    setView("search");
    setSearchTrigger((value) => value + 1);
  };

  const handleNavigate = (tab) => {
    if (tab === "home") {
      setTypeFilter("");
      setStatusFilter("");
    }
  };

  const handleImport = async (r) => {
    try {
      const provider = (r.provider || "").toLowerCase();
      const isTv = ["series", "tv", "cartoon", "anime"].includes((r.media_type || "").toLowerCase());
      if (provider === "tmdb" && r.external_id) {
        const url = isTv
          ? `/api/media/import/tmdb/tv/${encodeURIComponent(r.external_id)}`
          : `/api/media/import/tmdb/${encodeURIComponent(r.external_id)}`;
        await apiFetch(url, { method: "POST" });
      } else {
        await apiFetch("/api/media", {
          method: "POST",
          body: JSON.stringify({
            title: r.title,
            media_type: r.media_type || "Movie",
            language: r.language || "Unknown",
            cover_url: getPosterUrl(r),
            status: "Plan to Consume",
            progress: 0,
            total_units: r.total_units || null,
            unit_label: r.unit_label || (isTv ? "ep" : "min"),
            external_refs:
              r.external_refs ||
              (r.provider && r.external_id
                ? [{ provider: r.provider, external_id: String(r.external_id) }]
                : []),
          }),
        });
      }
      showToast(`Imported "${r.title}"`);
      setView("home");
      await loadMedia();
    } catch (err) {
      showToast(err.message, true);
    }
  };

  const incrementProgress = async (id) => {
    try {
      await apiFetch(`/api/media/${id}/progress`, { method: "POST" });
      await loadMedia();
      showToast("Progress +1");
    } catch (err) {
      showToast(err.message, true);
    }
  };

  const saveEdit = async (e) => {
    e.preventDefault();
    if (!editing) return;
    try {
      await apiFetch(`/api/media/${editing.id}`, {
        method: "PATCH",
        body: JSON.stringify({
          custom_title: editing.custom_title?.trim() || null,
          custom_language: editing.custom_language?.trim() || null,
          status: editing.status,
          rating: editing.rating === "" || editing.rating == null ? null : parseFloat(editing.rating),
          progress: parseInt(editing.progress, 10) || 0,
          total_units:
            editing.total_units === "" || editing.total_units == null
              ? null
              : parseInt(editing.total_units, 10),
          notes: editing.notes?.trim() || null,
        }),
      });
      setEditing(null);
      await loadMedia();
      showToast("Personal entry saved");
    } catch (err) {
      showToast(err.message, true);
    }
  };

  const deleteEntry = async (id) => {
    if (!window.confirm("Remove this entry from your personal list?")) return;
    try {
      await apiFetch(`/api/media/${id}`, { method: "DELETE" });
      setEditing(null);
      await loadMedia();
      showToast("Entry removed");
    } catch (err) {
      showToast(err.message, true);
    }
  };

  if (authLoading) {
    return (
      <div className="grid min-h-screen place-items-center bg-[#070a0f] text-sky-400">
        <div className="animate-pulse text-lg font-bold tracking-wide">Loading UniTrack...</div>
      </div>
    );
  }

  if (!user) {
    return (
      <div className="grid min-h-screen place-items-center bg-[radial-gradient(circle_at_50%_20%,rgba(56,189,248,0.16),transparent_45%),#070a0f] p-6">
        <motion.div
          initial={{ opacity: 0, y: 20, scale: 0.97 }}
          animate={{ opacity: 1, y: 0, scale: 1 }}
          transition={{ duration: 0.35 }}
          className="w-full max-w-md rounded-2xl border border-slate-800 bg-[#0e131d]/95 p-7 shadow-2xl"
        >
          <div className="text-center">
            <div className="text-3xl font-black italic tracking-tight">
              UNI<span className="text-sky-400">:TRACK</span>
            </div>
            <p className="mt-1 text-xs text-slate-400">Private friend-group media tracker</p>
          </div>

          <div className="mt-5 grid grid-cols-2 gap-2">
            {["login", "register"].map((mode) => (
              <button
                key={mode}
                type="button"
                onClick={() => setAuthMode(mode)}
                className={`rounded-lg py-2 text-sm font-bold capitalize transition ${
                  authMode === mode
                    ? "bg-sky-400 text-slate-950"
                    : "border border-slate-800 bg-slate-900 text-slate-400 hover:text-white"
                }`}
              >
                {mode}
              </button>
            ))}
          </div>

          <form onSubmit={handleAuthSubmit} className="mt-4 space-y-3">
            {authMode === "register" && (
              <input
                type="text"
                required
                placeholder="Display Name"
                value={authForm.display_name}
                onChange={(e) => setAuthForm({ ...authForm, display_name: e.target.value })}
                className="w-full rounded-lg border border-slate-800 bg-[#070a0f] px-3 py-2.5 text-sm outline-none focus:border-sky-400"
              />
            )}
            <input
              type="email"
              required
              placeholder="Email"
              value={authForm.email}
              onChange={(e) => setAuthForm({ ...authForm, email: e.target.value })}
              className="w-full rounded-lg border border-slate-800 bg-[#070a0f] px-3 py-2.5 text-sm outline-none focus:border-sky-400"
            />
            <div className="relative">
              <input
                type={showPassword ? "text" : "password"}
                required
                minLength={authMode === "register" ? 8 : 1}
                placeholder="Password"
                value={authForm.password}
                onChange={(e) => setAuthForm({ ...authForm, password: e.target.value })}
                className="w-full rounded-lg border border-slate-800 bg-[#070a0f] px-3 py-2.5 pr-11 text-sm outline-none focus:border-sky-400"
              />
              <button
                type="button"
                aria-label={showPassword ? "Hide password" : "Show password"}
                aria-pressed={showPassword}
                onClick={() => setShowPassword((visible) => !visible)}
                className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 transition hover:text-sky-400"
              >
                {showPassword ? <EyeOff size={17} /> : <Eye size={17} />}
              </button>
            </div>
            {authMode === "register" && (
              <input
                type="text"
                placeholder="Invite Code (friend group)"
                value={authForm.invite_code}
                onChange={(e) => setAuthForm({ ...authForm, invite_code: e.target.value })}
                className="w-full rounded-lg border border-slate-800 bg-[#070a0f] px-3 py-2.5 text-sm outline-none focus:border-sky-400"
              />
            )}
            <button
              type="submit"
              className="w-full rounded-lg bg-sky-400 py-2.5 text-sm font-bold text-slate-950 transition hover:bg-sky-300"
            >
              {authMode === "login" ? "Sign In" : "Create Account"}
            </button>
          </form>
        </motion.div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-[#070a0f] text-slate-100">
      <Sidebar
        key={user.id}
        onSelect={handleNavigate}
        onLogout={handleLogout}
        userId={user.id}
      />

      {/* Top Bar */}
      <header className="sticky top-0 z-20 flex h-16 items-center gap-4 border-b border-slate-800/60 bg-[#070a0f]/85 px-4 backdrop-blur-md sm:ml-[62px] sm:px-6">
        <button
          onClick={() => setView("home")}
          className="text-xl font-black italic tracking-tight"
        >
          UNI<span className="text-sky-400">:TRACK</span>
        </button>

        <form
          onSubmit={handleSearch}
          className="flex h-10 w-full max-w-md items-center gap-2 rounded-xl border border-slate-800 bg-[#0e131d] px-3 focus-within:border-sky-400/70"
        >
          <Search size={15} className="text-slate-400" />
          <input
            id="unitrack-search-input"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search anime, movies, shows, songs..."
            className="w-full bg-transparent text-sm outline-none placeholder:text-slate-500"
          />
          <kbd className="hidden rounded border border-slate-700 px-1.5 py-0.5 text-[10px] text-slate-400 sm:inline">
            /
          </kbd>
        </form>

        <div className="ml-auto flex items-center gap-3">
          <div className="hidden rounded-lg border border-slate-800 bg-[#0e131d] p-0.5 sm:flex">
            {[
              ["ALL", ""],
              ["EN", "english"],
              ["JP", "japanese"],
            ].map(([label, val]) => (
              <button
                key={label}
                onClick={() => setLangFilter(val)}
                className={`rounded-md px-2.5 py-1 text-[11px] font-bold transition ${
                  langFilter === val ? "bg-slate-700 text-white" : "text-slate-400 hover:text-white"
                }`}
              >
                {label}
              </button>
            ))}
          </div>

          <div className="flex items-center gap-2 rounded-full border border-slate-800 bg-[#0e131d] py-1 pl-1 pr-3 text-xs font-semibold">
            <div className="grid h-6 w-6 place-items-center rounded-full bg-gradient-to-br from-sky-400 to-indigo-500 font-black text-slate-950">
              {(user.display_name || "U")[0].toUpperCase()}
            </div>
            <span className="hidden sm:inline">{user.display_name}</span>
          </div>
        </div>
      </header>

      {/* Main Content */}
      <main className="px-4 pb-14 pt-5 sm:ml-[62px] sm:px-6">
        <AnimatePresence mode="wait">
          <Routes location={location} key={location.pathname}>
            <Route path="/" element={<Navigate to="/home" replace />} />
            <Route
              path="/home"
              element={
                <motion.div
              key="home"
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -8 }}
              transition={{ duration: 0.2 }}
            >
              {/* Hero Banner */}
              <div className="relative mb-6 min-h-[300px] overflow-hidden rounded-2xl border border-slate-800 bg-[#0e131d] flex items-end">
                <AnimatePresence mode="wait">
                  {currentHero && (
                    <motion.div
                      key={currentHero.id}
                      initial={{ opacity: 0, scale: 1.03 }}
                      animate={{ opacity: 1, scale: 1 }}
                      exit={{ opacity: 0 }}
                      transition={{ duration: 0.5 }}
                      className="absolute inset-0"
                    >
                      {getPosterUrl(currentHero) && (
                        <img
                          src={getPosterUrl(currentHero)}
                          alt=""
                          className="h-full w-full object-cover opacity-40 blur-[1px]"
                        />
                      )}
                      <div className="absolute inset-0 bg-gradient-to-r from-[#070a0f] via-[#070a0f]/80 to-transparent" />
                      <div className="absolute inset-0 bg-gradient-to-t from-[#070a0f] via-transparent to-transparent" />
                    </motion.div>
                  )}
                </AnimatePresence>

                <div className="relative z-10 max-w-xl p-6 sm:p-8">
                  <div className="mb-3 flex flex-wrap gap-2 text-[11px] font-bold">
                    <span className="inline-flex items-center gap-1 rounded-md border border-amber-400/30 bg-slate-900/90 px-2 py-0.5 text-amber-400">
                      <Star size={12} fill="currentColor" />
                      {currentHero?.rating ?? "—"}
                    </span>
                    <span className="rounded-md border border-slate-700 bg-slate-900/90 px-2 py-0.5">
                      {(currentHero?.media_type || "READY").toUpperCase()}
                    </span>
                    <span className="rounded-md border border-sky-400/30 bg-slate-900/90 px-2 py-0.5 text-sky-400">
                      {(currentHero?.language || "MULTI-USER").toUpperCase()}
                    </span>
                  </div>

                  <h1 className="text-3xl font-black uppercase tracking-tight sm:text-5xl">
                    {currentHero?.title || "Welcome to UniTrack"}
                  </h1>
                  <p className="mt-2 line-clamp-2 text-sm text-slate-300">
                    {currentHero?.notes ||
                      "Search TMDB, AniList, or iTunes above to import your favorite movies, series, anime, or songs."}
                  </p>

                  <div className="mt-5 flex flex-wrap gap-3">
                    {currentHero ? (
                      <>
                        <button
                          onClick={() => incrementProgress(currentHero.id)}
                          className="inline-flex items-center gap-2 rounded-sm bg-sky-400 px-6 py-2.5 text-xs font-black uppercase tracking-wider text-slate-950 transition hover:bg-sky-300 [clip-path:polygon(0_0,100%_0,92%_100%,0_100%)]"
                        >
                          <Plus size={15} /> +1 Progress
                        </button>
                        <button
                          onClick={() => setEditing({ ...currentHero })}
                          className="inline-flex items-center gap-2 rounded-lg border border-slate-700 bg-slate-900/85 px-4 py-2.5 text-xs font-bold transition hover:border-slate-500"
                        >
                          <Info size={14} /> Details / Edit
                        </button>
                      </>
                    ) : (
                      <button
                        onClick={() => document.getElementById("unitrack-search-input")?.focus()}
                        className="inline-flex items-center gap-2 rounded-lg bg-sky-400 px-5 py-2.5 text-xs font-black uppercase text-slate-950 hover:bg-sky-300"
                      >
                        <Sparkles size={14} /> Start Importing
                      </button>
                    )}
                  </div>
                </div>

                {heroCandidates.length > 1 && (
                  <div className="absolute bottom-5 right-6 z-10 flex gap-1.5">
                    {heroCandidates.map((item, idx) => (
                      <button
                        key={item.id}
                        onClick={() => setHeroIdx(idx)}
                        className={`h-1.5 rounded-full transition-all ${
                          idx === heroIdx ? "w-6 bg-sky-400" : "w-2 bg-white/30 hover:bg-white/60"
                        }`}
                      />
                    ))}
                  </div>
                )}
              </div>

              <div className="grid gap-6 lg:grid-cols-[1fr_290px]">
                <div>
                  {/* Continue Watching */}
                  <div className="mb-3 flex items-center justify-between">
                    <h2 className="flex items-center gap-2 text-lg font-extrabold">
                      <span className="h-4 w-1 rounded bg-sky-400" />
                      Continue Watching
                    </h2>
                    <button
                      onClick={() => setStatusFilter(statusFilter ? "" : "In Progress")}
                      className="text-xs font-bold text-slate-400 transition hover:text-sky-400"
                    >
                      {statusFilter ? "Show all" : "View active →"}
                    </button>
                  </div>

                  {continueWatching.length ? (
                    <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
                      {continueWatching.map((item, i) => {
                        const pct =
                          item.total_units > 0
                            ? Math.min(100, Math.round((item.progress / item.total_units) * 100))
                            : 20;
                        return (
                          <motion.div
                            key={item.id}
                            initial={{ opacity: 0, y: 12 }}
                            animate={{ opacity: 1, y: 0 }}
                            transition={{ delay: i * 0.05 }}
                            className="group overflow-hidden rounded-xl border border-slate-800 bg-[#0e131d] transition hover:border-sky-400/50"
                          >
                            <div className="relative aspect-video overflow-hidden">
                              <MediaThumb item={item} />
                              <span className="absolute left-2 top-2 rounded bg-black/80 px-1.5 py-0.5 text-[10px] font-bold">
                                {item.unit_label?.toUpperCase()} {item.progress}
                              </span>
                              <span className="absolute bottom-2 right-2 rounded bg-black/80 px-1.5 py-0.5 text-[10px] font-bold">
                                {item.progress}
                                {item.total_units ? `/${item.total_units}` : ""}
                              </span>
                              <button
                                onClick={() => incrementProgress(item.id)}
                                className="absolute inset-0 flex items-center justify-center bg-black/50 opacity-0 transition group-hover:opacity-100"
                              >
                                <span className="rounded-lg bg-sky-400 px-3 py-1.5 text-xs font-black text-slate-950">
                                  +1
                                </span>
                              </button>
                            </div>
                            <div className="h-1 bg-slate-800">
                              <div className="h-full bg-sky-400 transition-all" style={{ width: `${pct}%` }} />
                            </div>
                            <div
                              onClick={() => setEditing({ ...item })}
                              className="flex cursor-pointer items-center justify-between gap-2 px-3 py-2"
                            >
                              <span className="truncate text-xs font-bold">{item.title}</span>
                              <span className="text-[11px] font-bold text-sky-400">Edit</span>
                            </div>
                          </motion.div>
                        );
                      })}
                    </div>
                  ) : (
                    <div className="rounded-xl border border-dashed border-slate-800 bg-[#0e131d] p-6 text-center text-sm text-slate-400">
                      No active items yet. Click <strong>+1 Progress</strong> on any title to start.
                    </div>
                  )}

                  {/* My Library */}
                  <div className="mb-3 mt-7 flex flex-wrap items-center justify-between gap-2">
                    <h2 className="flex items-center gap-2 text-lg font-extrabold">
                      <span className="h-4 w-1 rounded bg-sky-400" />
                      My Library
                    </h2>
                    <div className="flex flex-wrap gap-1.5">
                      {TYPES.map((t) => (
                        <button
                          key={t || "all"}
                          onClick={() => setTypeFilter(t)}
                          className={`rounded-lg px-2.5 py-1 text-xs font-bold transition ${
                            typeFilter === t
                              ? "border border-sky-400/40 bg-sky-400/15 text-sky-400"
                              : "text-slate-400 hover:bg-slate-800 hover:text-white"
                          }`}
                        >
                          {t || "All"}
                        </button>
                      ))}
                    </div>
                  </div>

                  {filteredLibrary.length ? (
                    <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 md:grid-cols-4 xl:grid-cols-5">
                      {filteredLibrary.map((item, i) => (
                        <motion.div
                          key={item.id}
                          layout
                          initial={{ opacity: 0, y: 12 }}
                          animate={{ opacity: 1, y: 0 }}
                          transition={{ delay: i * 0.03 }}
                          onClick={() => setEditing({ ...item })}
                          className="group cursor-pointer"
                        >
                          <div className="relative aspect-[2/3] overflow-hidden rounded-xl border border-slate-800 bg-[#0e131d] transition group-hover:-translate-y-1 group-hover:border-sky-400/60">
                            <MediaThumb item={item} />
                            <div className="absolute inset-x-2 top-2 flex justify-between">
                              <span className="inline-flex items-center gap-1 rounded bg-black/80 px-1.5 py-0.5 text-[10px] font-bold text-amber-400">
                                ★ {item.rating ?? "—"}
                              </span>
                              {(item.custom_title || item.custom_language) && (
                                <span className="rounded border border-amber-400/40 bg-black/80 px-1.5 py-0.5 text-[10px] font-bold text-amber-300">
                                  Custom
                                </span>
                              )}
                            </div>
                            <div className="absolute inset-x-2 bottom-2 flex items-center justify-between rounded-md bg-black/85 px-2 py-1 text-[10px] font-bold">
                              <span>
                                {item.progress}
                                {item.total_units ? `/${item.total_units}` : ""} {item.unit_label}
                              </span>
                              <button
                                onClick={(e) => {
                                  e.stopPropagation();
                                  incrementProgress(item.id);
                                }}
                                className="text-sky-400 hover:underline"
                              >
                                +1
                              </button>
                            </div>
                          </div>
                          <div className="mt-1.5 truncate text-xs font-bold">{item.title}</div>
                          <div className="flex justify-between text-[11px] text-slate-400">
                            <span className="truncate">{item.media_type}</span>
                            <span>{item.language || "—"}</span>
                          </div>
                        </motion.div>
                      ))}
                    </div>
                  ) : (
                    <div className="rounded-xl border border-dashed border-slate-800 bg-[#0e131d] p-8 text-center text-sm text-slate-400">
                      No matching titles in your library.
                    </div>
                  )}
                </div>

                <RightRail
                  entries={entries}
                  onImport={handleImport}
                  onEdit={(item) => setEditing({ ...item })}
                />
              </div>
                </motion.div>
              }
            />
            <Route
              path="/search"
              element={
                <SearchView
                  query={searchQuery}
                  searchTrigger={searchTrigger}
                  onImport={handleImport}
                />
              }
            />
            <Route
              path="/movies"
              element={
                <CategoryPage
                  category="movie"
                  entries={entries}
                  onImport={handleImport}
                  onProgress={incrementProgress}
                  onEdit={(item) => setEditing({ ...item })}
                />
              }
            />
            <Route
              path="/series"
              element={
                <CategoryPage
                  category="series"
                  entries={entries}
                  onImport={handleImport}
                  onProgress={incrementProgress}
                  onEdit={(item) => setEditing({ ...item })}
                />
              }
            />
            <Route
              path="/anime"
              element={
                <CategoryPage
                  category="anime"
                  entries={entries}
                  onImport={handleImport}
                  onProgress={incrementProgress}
                  onEdit={(item) => setEditing({ ...item })}
                />
              }
            />
            <Route
              path="/cartoons"
              element={
                <CategoryPage
                  category="cartoon"
                  entries={entries}
                  onImport={handleImport}
                  onProgress={incrementProgress}
                  onEdit={(item) => setEditing({ ...item })}
                />
              }
            />
            <Route
              path="/manga"
              element={
                <CategoryPage
                  category="manga"
                  entries={entries}
                  onImport={handleImport}
                  onProgress={incrementProgress}
                  onEdit={(item) => setEditing({ ...item })}
                />
              }
            />
            <Route
              path="/manhwa"
              element={
                <CategoryPage
                  category="manhwa"
                  entries={entries}
                  onImport={handleImport}
                  onProgress={incrementProgress}
                  onEdit={(item) => setEditing({ ...item })}
                />
              }
            />
            <Route
              path="/songs"
              element={
                <CategoryPage
                  category="song"
                  entries={entries}
                  onImport={handleImport}
                  onProgress={incrementProgress}
                  onEdit={(item) => setEditing({ ...item })}
                />
              }
            />
            <Route path="*" element={<Navigate to="/home" replace />} />
          </Routes>
        </AnimatePresence>
      </main>

      {/* Edit Modal */}
      <AnimatePresence>
        {editing && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onClick={() => setEditing(null)}
            className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm"
          >
            <motion.div
              initial={{ opacity: 0, scale: 0.94, y: 12 }}
              animate={{ opacity: 1, scale: 1, y: 0 }}
              exit={{ opacity: 0, scale: 0.94 }}
              onClick={(e) => e.stopPropagation()}
              className="w-full max-w-md rounded-2xl border border-slate-800 bg-[#0e131d] p-6 shadow-2xl"
            >
              <div className="mb-4 flex items-center justify-between">
                <h3 className="text-lg font-extrabold">Edit Personal Entry</h3>
                <button onClick={() => setEditing(null)} className="text-slate-400 hover:text-white">
                  <X size={18} />
                </button>
              </div>
              <form onSubmit={saveEdit} className="space-y-3">
                <div>
                  <label className="mb-1 block text-xs text-slate-400">
                    Private Title Override (blank = shared catalog)
                  </label>
                  <input
                    value={editing.custom_title || ""}
                    onChange={(e) => setEditing({ ...editing, custom_title: e.target.value })}
                    className="w-full rounded-lg border border-slate-800 bg-[#070a0f] px-3 py-2 text-sm outline-none focus:border-sky-400"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs text-slate-400">
                    Private Language Override (blank = shared catalog)
                  </label>
                  <input
                    value={editing.custom_language || ""}
                    onChange={(e) => setEditing({ ...editing, custom_language: e.target.value })}
                    className="w-full rounded-lg border border-slate-800 bg-[#070a0f] px-3 py-2 text-sm outline-none focus:border-sky-400"
                  />
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="mb-1 block text-xs text-slate-400">Status</label>
                    <select
                      value={editing.status}
                      onChange={(e) => setEditing({ ...editing, status: e.target.value })}
                      className="w-full rounded-lg border border-slate-800 bg-[#070a0f] px-3 py-2 text-sm outline-none focus:border-sky-400"
                    >
                      {STATUSES.map((s) => (
                        <option key={s} value={s}>
                          {s}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="mb-1 block text-xs text-slate-400">Rating (0–10)</label>
                    <input
                      type="number"
                      step="0.1"
                      min="0"
                      max="10"
                      value={editing.rating ?? ""}
                      onChange={(e) => setEditing({ ...editing, rating: e.target.value })}
                      className="w-full rounded-lg border border-slate-800 bg-[#070a0f] px-3 py-2 text-sm outline-none focus:border-sky-400"
                    />
                  </div>
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="mb-1 block text-xs text-slate-400">Progress</label>
                    <input
                      type="number"
                      min="0"
                      value={editing.progress}
                      onChange={(e) => setEditing({ ...editing, progress: e.target.value })}
                      className="w-full rounded-lg border border-slate-800 bg-[#070a0f] px-3 py-2 text-sm outline-none focus:border-sky-400"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs text-slate-400">Total Units</label>
                    <input
                      type="number"
                      min="0"
                      value={editing.total_units ?? ""}
                      onChange={(e) => setEditing({ ...editing, total_units: e.target.value })}
                      className="w-full rounded-lg border border-slate-800 bg-[#070a0f] px-3 py-2 text-sm outline-none focus:border-sky-400"
                    />
                  </div>
                </div>
                <div>
                  <label className="mb-1 block text-xs text-slate-400">Private Notes</label>
                  <textarea
                    rows={3}
                    value={editing.notes || ""}
                    onChange={(e) => setEditing({ ...editing, notes: e.target.value })}
                    className="w-full rounded-lg border border-slate-800 bg-[#070a0f] px-3 py-2 text-sm outline-none focus:border-sky-400"
                  />
                </div>
                <div className="flex items-center justify-between pt-2">
                  <button
                    type="button"
                    onClick={() => deleteEntry(editing.id)}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-rose-500/30 bg-rose-500/15 px-3 py-2 text-xs font-bold text-rose-300 hover:bg-rose-500/25"
                  >
                    <Trash2 size={14} /> Delete
                  </button>
                  <div className="flex gap-2">
                    <button
                      type="button"
                      onClick={() => setEditing(null)}
                      className="rounded-lg border border-slate-700 px-4 py-2 text-xs font-bold text-slate-300 hover:bg-slate-800"
                    >
                      Cancel
                    </button>
                    <button
                      type="submit"
                      className="rounded-lg bg-sky-400 px-5 py-2 text-xs font-black text-slate-950 hover:bg-sky-300"
                    >
                      Save
                    </button>
                  </div>
                </div>
              </form>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>

      {/* Toast */}
      <AnimatePresence>
        {toast && (
          <motion.div
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: 16 }}
            className={`fixed bottom-5 right-5 z-50 rounded-xl border px-4 py-2.5 text-xs font-bold shadow-xl ${
              toast.isError
                ? "border-rose-500/50 bg-rose-950 text-rose-200"
                : "border-slate-700 bg-slate-900 text-white"
            }`}
          >
            {toast.message}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}