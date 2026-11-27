export class Raw {
  constructor(s) { this.s = String(s); }
  toString() { return this.s; }
}
export const raw = (s) => new Raw(s);

const ESC = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
export const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ESC[c]);

function part(v) {
  if (v instanceof Raw) return v.s;
  if (Array.isArray(v)) return v.map(part).join("");
  if (v === null || v === undefined) return "";
  return esc(v);
}

/** Tagged template that escapes every interpolated value unless it is wrapped with raw() or comes from html``. null and undefined render as empty; booleans render as "true" or "false" so they work in attributes. */
export function html(strings, ...vals) {
  let out = strings[0];
  vals.forEach((v, i) => { out += part(v) + strings[i + 1]; });
  return new Raw(out);
}

export function mount(el, content) {
  el.innerHTML = content instanceof Raw ? content.s : esc(content);
}

export const nf = (x, d = 1) =>
  Number(x).toLocaleString("id-ID", { minimumFractionDigits: d, maximumFractionDigits: d });
export const signed = (x, d = 1) => (x > 0.00001 ? "+" : x < -0.00001 ? "\u2212" : "") + nf(Math.abs(x), d);

export function fmtIndicator(meta, key, v) {
  const m = meta[key];
  const s = nf(v, m.dec);
  if (!m.unit) return s;
  return m.unit === "%" ? s + "%" : `${s} ${m.unit}`;
}

export const statusKey = (s) => s.toLowerCase();
const SHAPES = {
  aman: '<svg viewBox="0 0 12 12" aria-hidden="true"><circle cx="6" cy="6" r="5" fill="currentColor"/></svg>',
  waspada: '<svg viewBox="0 0 12 12" aria-hidden="true"><path d="M6 1l5.5 10h-11z" fill="currentColor"/></svg>',
  siaga: '<svg viewBox="0 0 12 12" aria-hidden="true"><rect x="1" y="1" width="10" height="10" rx="1.5" fill="currentColor"/></svg>',
};
export const badge = (status) =>
  raw(`<span class="badge ${statusKey(status)}">${SHAPES[statusKey(status)]}${esc(status)}</span>`);

export const scoreStep = (s) => (s < 20 ? 0 : s < 40 ? 1 : s < 65 ? 2 : s < 80 ? 3 : 4);
export const ISLANDS = ["Sumatra", "Jawa", "Kalimantan", "Sulawesi", "Sunda Kecil", "Maluku & Papua"];

export function debounce(fn, ms = 200) {
  let t;
  return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); };
}
