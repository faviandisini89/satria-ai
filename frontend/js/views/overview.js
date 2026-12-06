import { api } from "../api.js";
import * as S from "../state.js";
import { html, raw, mount, nf, signed, fmtIndicator, badge, scoreStep, ISLANDS, esc } from "../format.js";
import { gauge, sparkline, quadrant, biplot, meter } from "../charts.js";
import { term, skeleton, errorState } from "../ui.js";

const ATTENTION = { tpt: "above", gini: "above", ipm: "below", rls: "below", tpak: "below", ump: "below" };
const MODES = [["itpk", "Tekanan"], ["klaster", "Klaster"], ["pulau", "Pulau"]];
const TABS = [["peringkat", "Peringkat"], ["kuadran", "Level dan tren"], ["korelasi", "Yang berkaitan"], ["pca", "Sebaran PCA"]];
let mapGeoPromise = null;
const loadGeo = () => (mapGeoPromise ??= fetch("data/indonesia-map.json").then((r) => {
  if (!r.ok) throw new Error("Gagal memuat data peta");
  return r.json();
}));

export async function render(root, ctx) {
  const meta = S.get("meta");
  const local = {
    colorMode: "itpk", view: window.innerWidth < 720 ? "daftar" : "peta", tab: "peringkat",
    sortKey: "itpk", sortDir: -1, filter: "", expand: false, cluster: null, data: [], geo: null, extras: {},
  };
  let alive = true;

  root.innerHTML = html`
    <header class="page-head"><div class="eyebrow">Peta dan rapor</div>
      <h1>Seberapa ketat persaingan kerja di provinsi Anda?</h1>
      <p>Pilih provinsi di peta atau daftar. Skor ${term("ITPK")} dari 0 sampai 100: semakin tinggi, semakin ketat orang bersaing mendapatkan pekerjaan layak.</p></header>
    <div class="grid-2">
      <div>
        <section class="card" id="map-card" aria-labelledby="map-title">
          <div class="card-head"><div><h2 id="map-title">38 provinsi</h2><p id="map-sub"></p></div>
            <div class="row" style="align-items:center">
              <div class="seg" role="group" aria-label="Warna peta" id="seg-mode">${MODES.map(([k, l]) => html`<button type="button" data-mode="${k}" aria-pressed="${k === local.colorMode}">${l}</button>`)}</div>
              <label class="sr" for="year-sel">Tahun</label>
              <select class="select" id="year-sel" style="width:auto">${meta.tahun.map((y) => html`<option value="${y}" ${y === S.get("year") ? raw("selected") : ""}>${y}</option>`)}</select>
              <div class="seg" role="group" aria-label="Tampilan" id="seg-view"><button type="button" data-view="peta" aria-pressed="${local.view === "peta"}">Peta</button><button type="button" data-view="daftar" aria-pressed="${local.view === "daftar"}">Daftar</button></div>
            </div></div>
          <div id="map-body">${skeleton(6)}</div><div class="legend" id="legend"></div>
        </section>
        <section class="card" aria-labelledby="an-title"><div class="card-head"><div><h2 id="an-title">Bandingkan antar provinsi</h2></div>
          <div class="seg" role="group" aria-label="Jenis analisis" id="seg-tab">${TABS.map(([k, l]) => html`<button type="button" data-tab="${k}" class="${k === "pca" ? "detail-only" : ""}" aria-pressed="${k === local.tab}">${l}</button>`)}</div></div>
          <div id="an-body">${skeleton(5)}</div></section>
      </div>
      <aside class="sticky" aria-label="Rapor provinsi"><section class="card" id="rapor" aria-live="polite"></section></aside>
    </div>`.s;

  const $ = (s) => root.querySelector(s);
  const byName = () => Object.fromEntries(local.data.map((p) => [p.nama, p]));
  const sdOf = (k) => { const v = local.data.map((p) => p[k]); const m = v.reduce((a, b) => a + b, 0) / v.length; return Math.sqrt(v.reduce((a, b) => a + (b - m) ** 2, 0) / v.length) || 1; };

  function tileClass(p) {
    if (local.colorMode === "itpk") return "t" + scoreStep(p.itpk);
    if (local.colorMode === "klaster") return "k" + p.klaster;
    return "i" + (ISLANDS.indexOf(p.pulau) + 1);
  }

  function renderLegend() {
    const el = $("#legend");
    if (local.colorMode === "itpk") {
      mount(el, html`<span><i class="t0"></i><i class="t1"></i>Aman (di bawah 40)</span><span><i class="t2"></i>Waspada (40 sampai 64)</span><span><i class="t3"></i><i class="t4"></i>Siaga (65 ke atas)</span>`);
    } else if (local.colorMode === "klaster") {
      mount(el, html`${Object.entries(meta.klaster).map(([k, c]) => html`<button type="button" data-cl="${k}" aria-pressed="${local.cluster === Number(k)}"><i class="k${k}"></i>${c.kode} ${c.nama} (${c.n})</button>`)}`);
    } else {
      mount(el, html`${ISLANDS.map((n, i) => html`<span><i class="i${i + 1}"></i>${n}</span>`)}`);
    }
  }

  function attachMapBehavior(wrap, svg, geo) {
    const tip = wrap.querySelector(".map-tooltip");
    const mapByName = byName();
    const vb = { x: 0, y: 0, w: geo.width, h: geo.height };
    const clamp = () => {
      vb.w = Math.min(geo.width, Math.max(geo.width / 6, vb.w));
      vb.h = vb.w * (geo.height / geo.width);
      vb.x = Math.min(geo.width - vb.w, Math.max(0, vb.x));
      vb.y = Math.min(geo.height - vb.h, Math.max(0, vb.y));
    };
    const apply = () => svg.setAttribute("viewBox", `${vb.x.toFixed(1)} ${vb.y.toFixed(1)} ${vb.w.toFixed(1)} ${vb.h.toFixed(1)}`);
    const zoomAt = (factor, rx = 0.5, ry = 0.5) => {
      const nw = Math.min(geo.width, Math.max(geo.width / 6, vb.w * factor));
      const nh = nw * (geo.height / geo.width);
      vb.x += (vb.w - nw) * rx;
      vb.y += (vb.h - nh) * ry;
      vb.w = nw; vb.h = nh;
      clamp(); apply();
    };
    wrap.querySelector("[data-zoom=in]").addEventListener("click", () => zoomAt(0.7));
    wrap.querySelector("[data-zoom=out]").addEventListener("click", () => zoomAt(1 / 0.7));
    wrap.querySelector("[data-zoom=reset]").addEventListener("click", () => { vb.x = 0; vb.y = 0; vb.w = geo.width; vb.h = geo.height; apply(); });
    svg.addEventListener("wheel", (e) => {
      e.preventDefault();
      const r = svg.getBoundingClientRect();
      zoomAt(e.deltaY < 0 ? 0.82 : 1 / 0.82, (e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height);
    }, { passive: false });
    let drag = null, moved = false;
    svg.addEventListener("pointerdown", (e) => {
      if (e.button !== 0) return;
      drag = { sx: e.clientX, sy: e.clientY, vx: vb.x, vy: vb.y };
      moved = false;
    });
    window.addEventListener("pointermove", (e) => {
      if (!drag) return;
      const dx = e.clientX - drag.sx, dy = e.clientY - drag.sy;
      if (!moved && Math.hypot(dx, dy) > 4) { moved = true; svg.classList.add("dragging"); }
      if (moved) {
        const r = svg.getBoundingClientRect();
        vb.x = drag.vx - dx * (vb.w / r.width);
        vb.y = drag.vy - dy * (vb.h / r.height);
        clamp(); apply();
      }
    });
    window.addEventListener("pointerup", () => { drag = null; svg.classList.remove("dragging"); });
    svg.addEventListener("click", (e) => { if (moved) { e.stopPropagation(); moved = false; } }, true);
    svg.addEventListener("pointermove", (e) => {
      if (moved) { tip.classList.remove("show"); return; }
      const g = e.target.closest(".prov-shape");
      if (!g) { tip.classList.remove("show"); return; }
      const p = mapByName[g.dataset.p];
      if (!p) return;
      tip.innerHTML = `<b>${esc(p.nama)}</b><small>ITPK ${nf(p.itpk, 0)} · ${esc(p.status)} · #${p.peringkat}</small>`;
      const r = wrap.getBoundingClientRect();
      const left = Math.min(r.width - 180, Math.max(8, e.clientX - r.left + 12));
      const top = Math.max(8, e.clientY - r.top - 48);
      tip.style.left = `${left}px`;
      tip.style.top = `${top}px`;
      tip.classList.add("show");
    });
    svg.addEventListener("pointerleave", () => tip.classList.remove("show"));
  }

  function renderMap() {
    const sel = S.get("sel");
    $("#map-sub").textContent = `Skor ITPK ${S.get("year")}. Warna menunjukkan ${local.colorMode === "itpk" ? "tekanan persaingan" : local.colorMode === "klaster" ? "klaster data" : "pembagian 6 pulau"}.`;
    if (local.view === "peta" && local.geo) {
      const geo = local.geo;
      mount($("#map-body"), html`<div class="geomap-wrap">
        <div class="map-controls" aria-label="Kontrol peta">
          <button type="button" data-zoom="in" title="Perbesar" aria-label="Perbesar peta">+</button>
          <button type="button" data-zoom="out" title="Perkecil" aria-label="Perkecil peta">&minus;</button>
          <button type="button" data-zoom="reset" title="Reset tampilan" aria-label="Reset tampilan peta">Reset</button>
        </div>
        <svg class="geomap" id="geomap" viewBox="0 0 ${geo.width} ${geo.height}" role="group" aria-label="Peta Indonesia 38 provinsi">
          ${raw(local.data.map((p) => {
            const g = geo.provinces[p.nama];
            if (!g) return "";
            const cls = `prov-shape ${tileClass(p)} ${local.cluster && p.klaster !== local.cluster ? "dim" : ""}`;
            const pin = p.nama === "DKI Jakarta" ? `<circle class="prov-pin" cx="${g.cx}" cy="${g.cy}" r="5.5"/>` : "";
            return `<g class="${cls}" data-p="${esc(p.nama)}" tabindex="0" role="button" aria-pressed="${p.nama === sel}" aria-label="${esc(p.nama)}, skor ${nf(p.itpk, 0)}, ${esc(p.status)}, peringkat ${p.peringkat}"><path d="${g.d}"/>${pin}</g>`;
          }).join(""))}
        </svg>
        <div class="map-tooltip" aria-hidden="true"></div>
      </div><p class="tiny muted" style="margin:8px 0 0">Arahkan kursor untuk ringkasan. Gulir atau seret peta untuk memperbesar dan menggeser.</p>`);
      attachMapBehavior($("#map-body .geomap-wrap"), $("#geomap"), geo);
    } else {
      const rows = [...local.data].sort((a, b) => b.itpk - a.itpk);
      mount($("#map-body"), html`<div class="listview">${rows.map((p) => html`<button type="button" class="listrow" data-p="${p.nama}" aria-pressed="${p.nama === sel}">
        <span class="num muted">${p.peringkat}</span><span><span class="nm" style="display:block">${p.nama}</span><span class="tiny muted">${p.pulau} · ${meta.klaster[p.klaster].kode}</span></span>
        <span style="text-align:right"><b class="num">${nf(p.itpk, 0)}</b> ${raw(meter(p.itpk))}</span></button>`)}</div>`);
    }
    renderLegend();
  }

  function indicatorRow(k, d, sd) {
    const m = d.indikator[k], z = (m.nilai - m.median) / sd[k];
    const w = Math.min(50, Math.abs(z) * 22);
    const attention = ATTENTION[k] === (m.nilai > m.median ? "above" : "below") && Math.abs(z) > 0.15;
    const style = m.nilai >= m.median ? `left:50%;width:${w}%` : `left:${50 - w}%;width:${w}%`;
    return html`<div class="ind"><div class="lab">${term(meta.indikator[k].short)} <span class="muted">${meta.indikator[k].label}</span></div>
      <div class="val">${fmtIndicator(meta.indikator, k, m.nilai)}</div>
      <div class="bar" role="img" aria-label="${m.arah} median nasional"><i class="${attention ? "hi" : ""}" style="${style}"></i></div>
      <div class="cmp">${m.arah === "sama" ? "Sama dengan" : `${m.nilai > m.median ? "Di atas" : "Di bawah"}`} median nasional ${fmtIndicator(meta.indikator, k, m.median)}</div></div>`;
  }

  async function renderRapor() {
    const el = $("#rapor");
    const name = S.get("sel");
    if (!name) {
      mount(el, html`<div class="empty"><b>Belum ada provinsi dipilih</b>Klik satu provinsi di peta atau pilih dari daftar untuk melihat rapornya: skor, peringkat, masalah utama, dan tren.</div>`);
      return;
    }
    mount(el, skeleton(7));
    try {
      const d = await api.get(`/api/provinces/${encodeURIComponent(name)}?year=${S.get("year")}`);
      if (!alive || S.get("sel") !== name) return;
      const sd = Object.fromEntries(Object.keys(meta.indikator).map((k) => [k, sdOf(k)]));
      const ch = d.perubahan_tpt_2021_2025;
      mount(el, html`<button class="btn sm ghost only-narrow noprint" type="button" data-back style="margin:-6px 0 6px -10px">\u2191 Kembali ke peta</button>
        <div class="card-head" style="margin-bottom:8px"><div><div class="eyebrow" style="margin-bottom:4px">${d.pulau}</div><h2 style="font-size:1.6rem">${d.nama}</h2></div>
          <span class="chip">Klaster ${d.klaster_info.kode}</span></div>
        <div class="report-top"><div>${raw(gauge(d.itpk))}</div>
          <div class="hero-meta"><div>${badge(d.status)}</div><div class="rank num">Peringkat ${d.peringkat} <span class="muted small" style="font-family:var(--sans)">dari ${meta.jumlah_provinsi}</span></div>
            <div class="tiny muted">1 = tekanan tertinggi. Data ${d.tahun}.</div></div></div>
        <p style="margin-top:14px"><b>${d.klaster_info.nama}.</b> ${d.klaster_info.deskripsi}</p>
        <div class="callout"><b>${d.tipe_masalah.tipe}</b>${d.tipe_masalah.penjelasan}</div>
        <div class="ind-list">${Object.keys(meta.indikator).map((k) => indicatorRow(k, d, sd))}</div>
        <div><div class="small" style="font-weight:700;margin-bottom:4px">Tren pengangguran terbuka (TPT)</div>${raw(sparkline(d.tren.tahun, d.tren.tpt))}
          <div class="tiny muted">${ch === null ? "Tren lima tahun tidak sebanding karena perubahan wilayah." : `Perubahan 2021 ke 2025: ${signed(ch, 2)} poin persen.`}</div></div>
        ${d.catatan_data.length ? html`<div class="notes">${d.catatan_data.map((n) => html`<div class="callout warn tiny"><b>Catatan data</b>${n}</div>`)}</div>` : ""}
        ${S.get("role") === "pencari"
          ? html`<div class="row noprint" style="margin-top:16px"><button class="btn primary" type="button" data-go="kerja">Cari provinsi tujuan</button></div>`
          : html`<div class="row noprint" style="margin-top:16px"><button class="btn" type="button" data-go="simulator">Coba skenario</button><button class="btn primary" type="button" data-go="rekomendasi">Buat rekomendasi</button><button class="btn ghost" type="button" data-go="sejenis">Provinsi sejenis</button></div>`}`);
    } catch (e) {
      mount(el, errorState("Rapor gagal dimuat", e.message));
      el.querySelector("[data-retry]").addEventListener("click", renderRapor);
    }
  }

  function renderRanking() {
    const rows = local.data.filter((p) => p.nama.toLowerCase().includes(local.filter.toLowerCase()))
      .sort((a, b) => (typeof a[local.sortKey] === "string" ? a[local.sortKey].localeCompare(b[local.sortKey]) : a[local.sortKey] - b[local.sortKey]) * local.sortDir);
    const limit = !local.filter && !local.expand ? 10 : rows.length;
    const shown = rows.slice(0, limit);
    const th = (k, l, n = false) => html`<th class="${n ? "n" : ""}" aria-sort="${local.sortKey === k ? (local.sortDir > 0 ? "ascending" : "descending") : "none"}"><button type="button" data-sort="${k}">${l}${local.sortKey === k ? (local.sortDir > 0 ? " \u2191" : " \u2193") : ""}</button></th>`;
    mount($("#an-body"), html`<div class="row" style="justify-content:space-between;margin-bottom:12px"><div class="field" style="flex:1;min-width:200px"><label for="rank-filter">Cari di tabel</label><input class="input" id="rank-filter" value="${local.filter}" placeholder="Nama provinsi"></div>
        <a class="btn" href="/api/export/panel.csv" download><svg aria-hidden="true"><use href="#i-download"/></svg>Unduh data bersih (CSV)</a></div>
      <div class="table-wrap"><table><thead><tr>${th("peringkat", "#", true)}${th("nama", "Provinsi")}${th("itpk", "Skor ITPK")}<th>Status</th>${th("tpt", "TPT", true)}${th("klaster", "Klaster")}</tr></thead>
        <tbody>${shown.map((p) => html`<tr data-p="${p.nama}" class="${p.nama === S.get("sel") ? "sel" : ""}" tabindex="0"><td class="n">${p.peringkat}</td><td><b>${p.nama}</b></td>
          <td><div class="bar-cell"><b class="num" style="min-width:2ch">${nf(p.itpk, 0)}</b>${raw(meter(p.itpk))}</div></td><td>${badge(p.status)}</td><td class="n">${nf(p.tpt, 2)}%</td><td><span class="chip">${meta.klaster[p.klaster].kode}</span></td></tr>`)}
          ${rows.length ? "" : html`<tr><td colspan="6" class="muted">Tidak ada provinsi yang cocok dengan pencarian.</td></tr>`}</tbody></table></div>
      <div class="row" style="justify-content:space-between;align-items:center;margin-top:10px"><p class="tiny muted" style="margin:0">Klik baris untuk membuka rapor. Urutkan dengan menekan judul kolom.</p>
        ${!local.filter && rows.length > 10 ? html`<button class="btn sm" type="button" data-expand>${local.expand ? "Tampilkan 10 teratas" : `Tampilkan semua ${rows.length} provinsi`}</button>` : ""}</div>`);
    const input = $("#rank-filter");
    input.addEventListener("input", () => { local.filter = input.value; const pos = input.selectionStart; renderRanking(); const n = $("#rank-filter"); n.focus(); n.setSelectionRange(pos, pos); });
  }

  async function renderAnalysis() {
    const body = $("#an-body");
    $("#seg-tab").querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", b.dataset.tab === local.tab));
    if (local.tab === "peringkat") return renderRanking();
    mount(body, skeleton(6));
    try {
      if (local.tab === "kuadran") {
        local.extras.q ??= await api.get("/api/analysis/quadrant");
        const none = local.extras.q.filter((p) => p.perubahan_tpt === null).map((p) => p.nama);
        mount(body, html`<p class="muted">Setiap titik adalah provinsi: tinggi-rendahnya tekanan persaingan (sumbu tegak) terhadap arah pengangguran sejak 2021 (sumbu datar). Provinsi bertekanan tinggi yang membaik adalah contoh belajar; yang memburuk perlu perhatian.</p>
          ${raw(quadrant(local.extras.q, S.get("sel")))}
          <div class="callout warn small" style="margin-top:12px"><b>Tidak ditampilkan</b>${none.join(", ")}: data 2021 sampai 2023 menyalin provinsi induk atau cakupan wilayah berubah, sehingga tren tidak sebanding.</div>`);
      } else if (local.tab === "korelasi") {
        local.extras.c ??= await api.get("/api/analysis/correlation");
        mount(body, html`<p class="muted">Seberapa searah indikator lain dengan pengangguran terbuka (TPT) di 38 provinsi pada 2025. Nilai mendekati 1 atau -1 berarti hubungan kuat. Berkaitan bukan berarti menyebabkan.</p>
          <div class="stack">${local.extras.c.map((c) => html`<div class="ind"><div class="lab">${term(meta.indikator[c.indikator].short)} <span class="muted">${meta.indikator[c.indikator].label}</span></div>
            <div class="val">${signed(c.r, 2)}</div><div class="bar"><i class="${c.r > 0 ? "hi" : ""}" style="${c.r >= 0 ? `left:50%;width:${Math.abs(c.r) * 50}%` : `left:${50 - Math.abs(c.r) * 50}%;width:${Math.abs(c.r) * 50}%`}"></i></div>
            <div class="cmp">${c.r < 0 ? "Berlawanan arah dengan TPT" : "Searah dengan TPT"}</div></div>`)}</div>
          <div class="callout" style="margin-top:14px"><b>Cara membaca</b>Lama sekolah dan IPM yang lebih tinggi justru searah dengan pengangguran lebih tinggi: tanda adanya pengangguran terdidik. Hubungan UMP dengan TPT lemah.</div>`);
      } else {
        local.extras.p ??= await api.get("/api/analysis/pca");
        mount(body, html`<p class="muted">Analisis komponen utama (PCA) merangkum enam indikator menjadi dua sumbu. Dua sumbu menangkap ${nf((local.extras.p.varians[0] + local.extras.p.varians[1]) * 100, 1)}% variasi antar provinsi. Warna titik mengikuti klaster; panah menunjukkan arah tiap indikator.</p>
          ${raw(biplot(local.extras.p, S.get("sel")))}
          <div class="legend">${Object.entries(meta.klaster).map(([k, c]) => html`<span><i class="k${k}"></i>${c.kode} ${c.nama}</span>`)}</div>
          <p class="tiny muted" style="margin-top:8px">PC1 menggambarkan kualifikasi (IPM, RLS) berhadapan dengan partisipasi kerja (TPAK); PC2 hampir seluruhnya upah (UMP).</p>`);
      }
    } catch (e) {
      mount(body, errorState("Analisis gagal dimuat", e.message));
      body.querySelector("[data-retry]").addEventListener("click", renderAnalysis);
    }
  }

  async function loadYear() {
    mount($("#map-body"), skeleton(6));
    try {
      const [data, geo] = await Promise.all([api.get(`/api/provinces?year=${S.get("year")}`), loadGeo()]);
      local.data = data;
      local.geo = geo;
      if (!alive) return;
      renderMap();
      renderAnalysis();
    } catch (e) {
      mount($("#map-body"), errorState("Peta gagal dimuat", e.message));
      $("#map-body [data-retry]").addEventListener("click", loadYear);
    }
  }

  let userPick = false;
  const select = (name) => { userPick = true; S.set("sel", name); };
  root.addEventListener("click", (e) => {
    const t = e.target;
    const p = t.closest("[data-p]"); if (p && root.contains(p)) { select(p.dataset.p); return; }
    const m = t.closest("[data-mode]"); if (m) { local.colorMode = m.dataset.mode; local.cluster = null; $("#seg-mode").querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", b === m)); renderMap(); return; }
    const v = t.closest("[data-view]"); if (v) { local.view = v.dataset.view; $("#seg-view").querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", b === v)); renderMap(); return; }
    const cl = t.closest("[data-cl]"); if (cl) { const k = Number(cl.dataset.cl); local.cluster = local.cluster === k ? null : k; renderMap(); return; }
    const tb = t.closest("[data-tab]"); if (tb) { local.tab = tb.dataset.tab; renderAnalysis(); return; }
    const ex = t.closest("[data-expand]"); if (ex) { local.expand = !local.expand; renderRanking(); return; }
    const bk = t.closest("[data-back]"); if (bk) { $("#map-card").scrollIntoView({ block: "start", behavior: "smooth" }); return; }
    const so = t.closest("[data-sort]"); if (so) { const k = so.dataset.sort; local.sortDir = local.sortKey === k ? -local.sortDir : (k === "nama" || k === "peringkat" || k === "klaster" ? 1 : -1); local.sortKey = k; renderRanking(); return; }
    const g = t.closest("#rapor [data-go]"); if (g) ctx.go(g.dataset.go);
  });
  root.addEventListener("keydown", (e) => {
    const tr = e.target.closest?.("tr[data-p], .prov-shape[data-p]"); if (tr && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); select(tr.dataset.p); }
    const pt = e.target.closest?.("[data-prov]"); if (pt && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); select(pt.dataset.prov); }
  });
  root.addEventListener("click", (e) => { const pt = e.target.closest("[data-prov]"); if (pt) select(pt.dataset.prov); });
  $("#year-sel").addEventListener("change", (e) => { S.set("year", Number(e.target.value)); loadYear(); renderRapor(); });

  const off = S.on("sel", () => {
    if (!alive) return;
    root.querySelectorAll("[data-p]").forEach((el) => {
      const on = el.dataset.p === S.get("sel");
      if (el.matches("button, .prov-shape")) el.setAttribute("aria-pressed", on); else el.classList.toggle("sel", on);
    });
    renderRapor();
    if (local.tab === "kuadran" || local.tab === "pca") renderAnalysis();
    if (userPick && window.matchMedia("(max-width:1099px)").matches) $("#rapor").scrollIntoView({ block: "start", behavior: window.matchMedia("(prefers-reduced-motion:reduce)").matches ? "auto" : "smooth" });
    userPick = false;
  });

  renderRapor();
  await loadYear();
  return () => { alive = false; off(); };
}
