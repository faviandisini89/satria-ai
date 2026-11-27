const listeners = new Map();
const store = {
  meta: null,
  provinces: [],
  year: 2025,
  sel: null,
  mode: localStorage.getItem("satria.mode") || "simple",
  role: localStorage.getItem("satria.role"),
  scenario: null,
};

export const get = (k) => store[k];

export function set(k, v) {
  store[k] = v;
  if (k === "mode") localStorage.setItem("satria.mode", v);
  if (k === "role" && v) localStorage.setItem("satria.role", v);
  (listeners.get(k) || []).forEach((fn) => fn(v));
}

export function on(k, fn) {
  if (!listeners.has(k)) listeners.set(k, []);
  listeners.get(k).push(fn);
  return () => listeners.set(k, listeners.get(k).filter((f) => f !== fn));
}

export function loadHistory() {
  try { return JSON.parse(localStorage.getItem("satria.history") || "[]"); } catch { return []; }
}

export function saveHistory(entry) {
  const list = [entry, ...loadHistory().filter((h) => h.id !== entry.id)].slice(0, 5);
  try { localStorage.setItem("satria.history", JSON.stringify(list)); } catch { /* storage full or blocked */ }
  return list;
}
