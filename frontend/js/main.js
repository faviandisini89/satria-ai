import { api } from "./api.js";
import * as S from "./state.js";
import { html, mount, esc } from "./format.js";
import { initTerms, startTour, toast } from "./ui.js";
import * as overview from "./views/overview.js";
import * as simulator from "./views/simulator.js";
import * as copilot from "./views/copilot.js";
import * as peers from "./views/peers.js";
import * as jobs from "./views/jobs.js";
import * as method from "./views/method.js";

const ROUTES = {
  peta: [overview, "Peta dan rapor"], simulator: [simulator, "Simulator"], rekomendasi: [copilot, "Rekomendasi AI"],
  sejenis: [peers, "Provinsi sejenis"], kerja: [jobs, "Cari kerja"], metodologi: [method, "Metodologi dan data"],
};
const ROLE_ROUTES = {
  pemerintah: new Set(["peta", "simulator", "rekomendasi", "sejenis", "metodologi"]),
  pencari: new Set(["kerja", "peta", "metodologi"]),
};
const defaultRoute = (role) => (role === "pencari" ? "kerja" : "peta");
const allowedRoutes = (role) => ROLE_ROUTES[role] || ROLE_ROUTES.pemerintah;
const view = document.getElementById("view");
let cleanup = null;
let renderToken = 0;
let firstRender = true;

function parseHash() {
  const raw = location.hash.replace(/^#\/?/, "");
  const [path, query = ""] = raw.split("?");
  return { route: ROUTES[path] ? path : null, params: new URLSearchParams(query) };
}

function syncHash(route) {
  const sel = S.get("sel");
  const url = `#/${route}${sel ? "?p=" + encodeURIComponent(sel) : ""}`;
  if (location.hash !== url) history.replaceState(null, "", url);
}

const ctx = {
  go(route) {
    const sel = S.get("sel");
    location.hash = `#/${route}${sel ? "?p=" + encodeURIComponent(sel) : ""}`;
  },
};

async function navigate() {
  const { route, params } = parseHash();
  const role = S.get("role");
  if (!route || !allowedRoutes(role).has(route)) { ctx.go(defaultRoute(role)); return; }
  const p = params.get("p");
  if (p && S.get("provinces").some((x) => x.nama === p) && S.get("sel") !== p) S.set("sel", p);
  const token = ++renderToken;
  if (cleanup) { try { cleanup(); } catch { /* view already gone */ } cleanup = null; }
  document.querySelectorAll("[data-route]").forEach((a) => {
    if (a.dataset.route === route) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
  });
  document.title = `${ROUTES[route][1]} | SATRIA-AI`;
  view.innerHTML = "";
  window.scrollTo(0, 0);
  try {
    const fn = await ROUTES[route][0].render(view, ctx);
    if (token !== renderToken) { fn?.(); return; }
    cleanup = fn || null;
    if (!firstRender) view.focus({ preventScroll: true });
    firstRender = false;
  } catch (e) {
    console.error(e);
    mount(view, html`<div class="callout danger" role="alert"><b>Halaman gagal ditampilkan</b>${e.message}<div style="margin-top:10px"><button class="btn sm" type="button" data-reload>Muat ulang</button></div></div>`);
  }
}

function applyRoleNav(role) {
  const allowed = allowedRoutes(role);
  document.body.dataset.role = role || "pemerintah";
  document.querySelectorAll("[data-route]").forEach((a) => { a.hidden = !allowed.has(a.dataset.route); });
  document.querySelectorAll("#nav .nav-label").forEach((lbl) => {
    let any = false;
    for (let el = lbl.nextElementSibling; el && !el.classList.contains("nav-label"); el = el.nextElementSibling) {
      if (el.matches("[data-route]") && !el.hidden) { any = true; break; }
    }
    lbl.hidden = !any;
  });
}

function setMode(mode) {
  S.set("mode", mode);
  document.body.dataset.level = mode;
  document.getElementById("mode-simple").setAttribute("aria-pressed", mode === "simple");
  document.getElementById("mode-detail").setAttribute("aria-pressed", mode === "detail");
}

function setTheme(t) {
  document.documentElement.dataset.theme = t;
  localStorage.setItem("satria.theme", t);
}

const TOUR = [
  { target: "#map-card", title: "Peta provinsi", text: "Setiap wilayah adalah satu provinsi di Indonesia. Warna gelap berarti persaingan kerja lebih ketat. Klik provinsi untuk melihat rapornya." },
  { target: "#rapor", title: "Rapor provinsi", text: "Skor, peringkat, masalah utama, dan tren muncul di sini. Dari sini Anda bisa mencoba skenario atau membuat rekomendasi." },
  { target: "#nav", title: "Menu", text: "Simulator mencoba skenario, Rekomendasi AI menyusun draf kebijakan, dan Provinsi sejenis membandingkan antar daerah." },
];

const TOUR_PENCARI = [
  { target: "#job-prov", title: "1. Pilih provinsi asal", text: "Pilih provinsi tempat Anda tinggal saat ini sebagai pembanding untuk mencari daerah dengan persaingan kerja lebih longgar." },
  { target: "#job-edu", title: "2. Pilih pendidikan terakhir", text: "Tentukan jenjang pendidikan terakhir Anda (SMA/SMK, Diploma, atau S1+) agar rekomendasi provinsi dan posisi kerja sesuai." },
  { target: "#job-field", title: "3. Pilih bidang pekerjaan", text: "Pilih bidang yang diminati (atau pilih 'Lainnya' untuk mengetik sendiri) supaya AI menyarankan posisi kerja yang relevan." },
  { target: "#go", title: "4. Cari provinsi & lowongan", text: "Klik tombol ini untuk melihat 3 provinsi tujuan terbaik, rekomendasi posisi dari AI, dan tautan langsung ke Karirhub, JobStreet, LinkedIn, serta Glints." },
  { target: "#out", title: "5. Hasil rekomendasi provinsi", text: "Daftar 3 provinsi tujuan dengan persaingan lebih longgar akan muncul di area ini lengkap dengan tombol 'Lihat rapor'." },
  { target: "#job-chat-card", title: "6. Konsultasi Karier AI", text: "Butuh saran soal CV, skill, atau bingung memilih daerah tujuan? Gunakan kotak chat ini untuk berkonsultasi langsung dengan AI." },
  { target: "#job-chips", title: "Pertanyaan cepat", text: "Klik salah satu tombol contoh pertanyaan di sini jika ingin langsung memulai konsultasi tanpa mengetik dari awal." },
  { target: "#job-chat-send", title: "Kirim pertanyaan", text: "Ketik pertanyaan Anda di kolom sebelah kiri lalu tekan tombol Kirim untuk mendapat jawaban dari AI." },
  { target: "#role-btn", title: "Ganti peran kapan saja", text: "Jika ingin melihat tampilan Perencana Daerah (peta, simulator, dan policy brief), klik tombol ini kapan saja." },
];

function runTour() {
  if (S.get("role") === "pencari") {
    if (parseHash().route !== "kerja") { ctx.go("kerja"); setTimeout(runTour, 500); return; }
    const visible = TOUR_PENCARI.filter((s) => { const el = document.querySelector(s.target); return el && el.offsetParent !== null; });
    startTour(visible.length ? visible : TOUR_PENCARI.slice(0, 1), () => localStorage.setItem("satria.tour.pencari", "1"));
    return;
  }
  if (parseHash().route !== "peta") { ctx.go("peta"); setTimeout(runTour, 700); return; }
  const visible = TOUR.filter((s) => { const el = document.querySelector(s.target); return el && el.offsetParent !== null; });
  startTour(visible.length ? visible : TOUR.slice(0, 1), () => localStorage.setItem("satria.tour", "1"));
}

function chooseRole() {
  const dlg = document.getElementById("role-dialog");
  dlg.showModal();
  dlg.addEventListener("click", function h(e) {
    const b = e.target.closest("[data-role]");
    if (!b) return;
    dlg.removeEventListener("click", h);
    S.set("role", b.dataset.role);
    dlg.close();
    ctx.go(b.dataset.role === "pencari" ? "kerja" : "peta");
    if (b.dataset.role === "pencari" && !localStorage.getItem("satria.tour.pencari")) setTimeout(runTour, 600);
    if (b.dataset.role === "pemerintah" && !localStorage.getItem("satria.tour")) setTimeout(runTour, 900);
  });
}

function fatal(message) {
  mount(view, html`<div class="callout danger" role="alert"><b>SATRIA-AI belum bisa dimulai</b>${message}<div style="margin-top:10px"><button class="btn sm" type="button" data-reload>Coba lagi</button></div></div>`);
}

async function boot() {
  setMode(S.get("mode"));
  applyRoleNav(S.get("role"));
  S.on("role", applyRoleNav);
  try {
    const [meta, provinces] = await Promise.all([api.get("/api/meta"), api.get("/api/provinces?year=2025")]);
    S.set("meta", meta);
    S.set("provinces", provinces);
  } catch (e) { fatal(e.message); return; }
  const meta = S.get("meta");
  initTerms(meta.glosarium);

  document.getElementById("prov-list").innerHTML = S.get("provinces").map((p) => `<option value="${esc(p.nama)}"></option>`).join("");
  const search = document.getElementById("global-search");
  search.addEventListener("input", () => {
    const hit = S.get("provinces").find((p) => p.nama.toLowerCase() === search.value.trim().toLowerCase());
    if (hit && S.get("sel") !== hit.nama) S.set("sel", hit.nama);
  });
  S.on("sel", (n) => { search.value = n || ""; syncHash(parseHash().route || "peta"); });

  document.getElementById("ai-status").innerHTML = meta.ai.aktif
    ? `<i class="dot"></i><span>AI aktif: ${esc(meta.ai.model)}</span>`
    : `<i class="dot off"></i><span>AI nonaktif: rekomendasi memakai aturan baku</span>`;
  document.getElementById("mode-simple").addEventListener("click", () => setMode("simple"));
  document.getElementById("mode-detail").addEventListener("click", () => setMode("detail"));
  document.getElementById("theme-btn").addEventListener("click", () => setTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark"));
  document.getElementById("tour-btn").addEventListener("click", runTour);
  document.getElementById("role-btn").addEventListener("click", chooseRole);
  window.addEventListener("hashchange", navigate);
  window.addEventListener("online", () => toast("Koneksi pulih."));
  window.addEventListener("offline", () => toast("Anda sedang offline. Beberapa fitur tidak akan berjalan.", "err"));

  if (!S.get("role")) { await navigate(); chooseRole(); }
  else {
    await navigate();
    if (S.get("role") === "pencari" && !localStorage.getItem("satria.tour.pencari")) setTimeout(runTour, 700);
  }
}

document.addEventListener("click", (e) => { if (e.target.closest("[data-reload]")) location.reload(); });
boot();
