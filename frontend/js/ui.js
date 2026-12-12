import { esc, html, raw } from "./format.js";

export function toast(message, kind = "info", ms = 4800) {
  const root = document.getElementById("toasts");
  const el = document.createElement("div");
  el.className = "toast" + (kind === "err" ? " err" : "");
  el.textContent = message;
  root.appendChild(el);
  setTimeout(() => el.remove(), ms);
}

export function downloadBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}

export async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    let ok = false;
    try { ok = document.execCommand("copy"); } catch { ok = false; }
    ta.remove();
    return ok;
  }
}

export const term = (label, key) =>
  raw(`<button type="button" class="term" data-term="${esc(key || label)}">${esc(label)}</button>`);

export const skeleton = (lines = 4) =>
  raw(`<div class="stack" aria-hidden="true">${Array.from({ length: lines }, (_, i) =>
    `<div class="skel" style="width:${100 - i * 12}%"></div>`).join("")}</div>`);

export function errorState(title, message, retry = true) {
  return html`<div class="callout danger" role="alert"><b>${title}</b>${message}
    ${retry ? raw(`<div style="margin-top:10px"><button class="btn sm" type="button" data-retry>Coba lagi</button></div>`) : ""}</div>`;
}

export function initTerms(glossary) {
  let open = null;
  const close = () => { document.getElementById("pop-root").innerHTML = ""; open = null; };
  document.addEventListener("click", (e) => {
    const t = e.target.closest(".term");
    if (!t) { close(); return; }
    if (open === t) { close(); return; }
    close();
    const text = glossary[t.dataset.term];
    if (!text) return;
    const r = t.getBoundingClientRect();
    const pop = document.createElement("div");
    pop.className = "pop";
    pop.setAttribute("role", "tooltip");
    pop.textContent = text;
    document.getElementById("pop-root").appendChild(pop);
    const w = pop.offsetWidth;
    pop.style.left = Math.max(8, Math.min(window.innerWidth - w - 8, r.left)) + "px";
    pop.style.top = (r.bottom + 8 + pop.offsetHeight > window.innerHeight ? r.top - pop.offsetHeight - 8 : r.bottom + 8) + "px";
    open = t;
  });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") close(); });
}

let activeTourCleanup = null;

export function startTour(steps, onDone) {
  activeTourCleanup?.();
  let i = 0;
  let box = null;
  let hl = null;
  const key = (e) => { if (e.key === "Escape") end(); };
  const onBodyClick = (e) => {
    const a = e.target.closest?.(".tour [data-act]");
    if (!a) return;
    if (a.dataset.act === "next") { if (i < steps.length - 1) { i++; show(); } else end(); }
    else if (a.dataset.act === "prev") { i--; show(); }
    else end();
  };
  const end = () => {
    box?.remove();
    hl?.classList.remove("tour-hl");
    document.removeEventListener("keydown", key);
    document.body.removeEventListener("click", onBodyClick);
    activeTourCleanup = null;
    onDone?.();
  };
  activeTourCleanup = () => {
    box?.remove();
    hl?.classList.remove("tour-hl");
    document.removeEventListener("keydown", key);
    document.body.removeEventListener("click", onBodyClick);
    activeTourCleanup = null;
  };
  const show = () => {
    hl?.classList.remove("tour-hl");
    const s = steps[i];
    hl = document.querySelector(s.target);
    box?.remove();
    box = document.createElement("div");
    box.className = "tour";
    box.setAttribute("role", "dialog");
    box.setAttribute("aria-label", "Panduan singkat");
    box.innerHTML = `<p class="tiny muted" style="margin-bottom:4px">Langkah ${i + 1} dari ${steps.length}</p>
      <h3 style="font-size:1.1rem;margin-bottom:6px">${esc(s.title)}</h3><p class="small">${esc(s.text)}</p>
      <div class="row" style="margin-top:12px;justify-content:space-between">
        <button class="btn sm ghost" type="button" data-act="skip">Lewati</button>
        <span class="row">${i > 0 ? '<button class="btn sm" type="button" data-act="prev">Kembali</button>' : ""}
        <button class="btn sm primary" type="button" data-act="next">${i === steps.length - 1 ? "Selesai" : "Lanjut"}</button></span></div>`;
    document.body.appendChild(box);
    if (hl) {
      hl.classList.add("tour-hl");
      hl.scrollIntoView({ block: "center", behavior: "auto" });
      const r = hl.getBoundingClientRect();
      const bw = box.offsetWidth, bh = box.offsetHeight;
      const below = r.bottom + 14 + bh < window.innerHeight;
      const rawTop = below ? r.bottom + 14 : r.top - bh - 14;
      box.style.top = Math.max(8, Math.min(window.innerHeight - bh - 8, rawTop)) + "px";
      box.style.left = Math.max(8, Math.min(window.innerWidth - bw - 8, r.left)) + "px";
    } else {
      box.style.top = "20%";
      box.style.left = "calc(50% - 160px)";
    }
    box.querySelector("[data-act=next]").focus();
  };
  document.addEventListener("keydown", key);
  document.body.addEventListener("click", onBodyClick);
  show();
}
