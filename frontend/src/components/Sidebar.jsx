import { useState } from "react";
import {
  ArrowDown,
  ArrowUp,
  ListOrdered,
  LogOut,
  RotateCcw,
  X,
} from "lucide-react";
import { NavLink } from "react-router-dom";
import { DEFAULT_SIDEBAR_TABS, loadSidebarOrder, saveSidebarOrder } from "../config/navTabs";

const TAB_ACCENTS = {
  home: "text-sky-400",
  search: "text-slate-300",
  movie: "text-amber-400",
  series: "text-blue-400",
  anime: "text-pink-400",
  cartoon: "text-emerald-400",
  manga: "text-purple-400",
  manhwa: "text-rose-400",
  song: "text-teal-400",
};

const TAB_MARKS = {
  home: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <path d="m3.5 10 8.5-7 8.5 7v10a1 1 0 0 1-1 1h-5.5v-6h-4v6H4.5a1 1 0 0 1-1-1z" />
    </svg>
  ),
  search: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
      <circle cx="10.8" cy="10.8" r="6.8" />
      <path d="m16 16 5 5" />
    </svg>
  ),
  movie: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <path d="M3 8h18v13H3zM3 8l2-5h18l-2 5" />
      <path d="m8 3 3 5m3-5 3 5M7 13h.01M12 13h.01M17 13h.01" />
    </svg>
  ),
  series: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <rect x="3" y="6" width="18" height="13" rx="2" />
      <path d="m8 3 4 3 4-3M8 22h8m-4-3v3" />
      <path d="m10 10 5 2.5-5 2.5z" />
    </svg>
  ),
  anime: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <path d="M5 20 12 4l7 16M8 14h8" />
      <path d="M19.5 3v4m-2-2h4M4 5v3M2.5 6.5h3" />
    </svg>
  ),
  cartoon: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <path d="M4 4h16a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2h-7l-5 3v-3H4a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2z" />
      <path d="M7 10h.01M12 10h.01M17 10h.01M8 14c2 2 6 2 8 0" />
    </svg>
  ),
  manga: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round">
      <rect x="3" y="2.5" width="18" height="19" rx="2" />
      <path d="M6 6h12M6 18h12" />
      <text x="12" y="15" textAnchor="middle" fill="currentColor" stroke="none" fontSize="8" fontWeight="700">漫</text>
    </svg>
  ),
  manhwa: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round">
      <path d="M6 3h12v18H6zM4 6h2m12 12h2" />
      <text x="12" y="15" textAnchor="middle" fill="currentColor" stroke="none" fontSize="8" fontWeight="700">한</text>
    </svg>
  ),
  song: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <path d="M4 14v-4m4 8V6m4 12V9m4 7V4m4 9v-3" />
      <path d="M16 4h4v8.5a2.5 2.5 0 1 1-2-2.45V4" />
    </svg>
  ),
};

const tabsById = Object.fromEntries(DEFAULT_SIDEBAR_TABS.map((tab) => [tab.id, tab]));

export default function Sidebar({ onSelect, onLogout, userId }) {
  const [order, setOrder] = useState(() => loadSidebarOrder(userId));
  const [reordering, setReordering] = useState(false);

  const updateOrder = (nextOrder) => {
    setOrder(saveSidebarOrder(userId, nextOrder));
  };

  const moveTab = (index, direction) => {
    const target = index + direction;
    if (target < 0 || target >= order.length) return;
    const nextOrder = [...order];
    [nextOrder[index], nextOrder[target]] = [nextOrder[target], nextOrder[index]];
    updateOrder(nextOrder);
  };

  return (
    <aside className="fixed inset-y-0 left-0 z-30 hidden w-[62px] flex-col items-center gap-2 overflow-y-auto border-r border-slate-800/70 bg-[#070a0f]/95 py-3 sm:flex">
      <div className="flex flex-col items-center gap-2">
        {order.map((tabId) => {
          const tab = tabsById[tabId];
          return (
            <NavLink
              key={tab.id}
              to={tab.path}
              onClick={() => onSelect?.(tab.id)}
              className={({ isActive }) => `grid h-10 w-10 place-items-center rounded-xl transition ${
                isActive
                  ? `border border-current/30 bg-current/10 ${TAB_ACCENTS[tab.id]}`
                  : "text-slate-400 hover:bg-slate-800/70 hover:text-white"
              }`}
              title={tab.label}
              aria-label={tab.label}
            >
              <span className="h-[18px] w-[18px]">{TAB_MARKS[tab.id]}</span>
              <span className="sr-only">{tab.label}</span>
            </NavLink>
          );
        })}
      </div>

      <div className="flex-1" />
      {reordering && (
        <div className="fixed bottom-14 left-[68px] z-50 w-64 rounded-xl border border-slate-700 bg-[#101722] p-3 shadow-2xl">
          <div className="mb-2 flex items-center justify-between">
            <h2 className="text-xs font-extrabold uppercase tracking-wide text-slate-200">Reorder tabs</h2>
            <button
              type="button"
              onClick={() => setReordering(false)}
              className="rounded p-1 text-slate-400 hover:bg-slate-800 hover:text-white"
              aria-label="Close reorder menu"
            >
              <X size={14} />
            </button>
          </div>
          <ol className="space-y-1">
            {order.map((tabId, index) => (
              <li key={tabId} className="flex items-center justify-between gap-2 rounded-lg bg-slate-900/70 px-2 py-1.5">
                <span className="truncate text-xs text-slate-200">{tabsById[tabId].label}</span>
                <span className="flex shrink-0 gap-1">
                  <button
                    type="button"
                    disabled={index === 0}
                    onClick={() => moveTab(index, -1)}
                    className="rounded p-1 text-slate-400 hover:bg-slate-700 hover:text-white disabled:opacity-30"
                    aria-label={`Move ${tabsById[tabId].label} up`}
                  >
                    <ArrowUp size={13} />
                  </button>
                  <button
                    type="button"
                    disabled={index === order.length - 1}
                    onClick={() => moveTab(index, 1)}
                    className="rounded p-1 text-slate-400 hover:bg-slate-700 hover:text-white disabled:opacity-30"
                    aria-label={`Move ${tabsById[tabId].label} down`}
                  >
                    <ArrowDown size={13} />
                  </button>
                </span>
              </li>
            ))}
          </ol>
          <button
            type="button"
            onClick={() => updateOrder(DEFAULT_SIDEBAR_TABS.map((tab) => tab.id))}
            className="mt-2 inline-flex w-full items-center justify-center gap-2 rounded-lg border border-slate-700 py-2 text-xs font-semibold text-slate-300 hover:bg-slate-800"
          >
            <RotateCcw size={13} /> Reset order
          </button>
        </div>
      )}
      <button
        type="button"
        onClick={() => setReordering((open) => !open)}
        className={`grid h-9 w-10 place-items-center rounded-xl transition ${
          reordering ? "bg-sky-400/15 text-sky-400" : "text-slate-500 hover:bg-slate-800 hover:text-white"
        }`}
        title="Reorder sidebar"
        aria-label="Reorder sidebar"
        aria-expanded={reordering}
      >
        <ListOrdered size={17} />
      </button>
      <button
        type="button"
        onClick={onLogout}
        className="grid h-10 w-10 place-items-center rounded-xl text-slate-400 transition hover:bg-rose-500/15 hover:text-rose-400"
        title="Logout"
        aria-label="Logout"
      >
        <LogOut size={18} />
      </button>
    </aside>
  );
}
