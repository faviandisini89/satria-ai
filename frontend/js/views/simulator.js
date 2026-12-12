import { api } from "../api.js";
import * as S from "../state.js";
import { html, raw, mount, nf, signed, badge, esc } from "../format.js";
import { gauge, lineBand } from "../charts.js";
import { term, skeleton, errorState, toast } from "../ui.js";

const SLIDERS = [
  { key: "ump_pct", label: "Kenaikan UMP", unit: "%", min: 0, max: 20, step: 0.5, hint: "Cenderung menaikkan skor: UMP tinggi menarik pencari kerja dari daerah lain." },
  { key: "rls", label: "Tambahan lama sekolah", unit: "tahun", min: 0, max: 1.5, step: 0.1, hint: "Cenderung menaikkan skor: lebih banyak lulusan berebut kursi formal." },
  { key: "ipm", label: "Tambahan IPM", unit: "poin", min: 0, max: 3, step: 0.1, hint: "Cenderung menaikkan skor: IPM memuat kualifikasi pendidikan." },
  { key: "tpak", label: "Tambahan partisipasi kerja (TPAK)", unit: "poin", min: -3, max: 5, step: 0.5, hint: "Menurunkan skor bila naik: lebih banyak penduduk terserap bekerja." },
];
const PRESETS = [["Fokus vokasi", { ump_pct: 0, rls: 0.5, ipm: 1, tpak: 2 }], ["Dorong padat karya", { ump_pct: 0, rls: 0, ipm: 0, tpak: 3 }], ["UMP naik tinggi", { ump_pct: 15, rls: 0, ipm: 0, tpak: 0 }]];
const ZERO = { ump_pct: 0, rls: 0, ipm: 0, tpak: 0 };

export async function render(root, ctx) {
  const meta = S.get("meta");
  const names = S.get("provinces").map((p) => p.nama);
  const local = { params: { ...ZERO }, result: null, trend: null, slots: {}, ctl: null };
  let alive = true;

  root.innerHTML = html`
    <header class="page-head"><div class="eyebrow">Simulator</div><h1>Apa yang bergeser jika kebijakan diubah?</h1>
      <p>Ubah empat indikator lalu hitung ulang skor ${term("ITPK")} dengan rumus yang sama. Hasil baru muncul setelah tombol ditekan. Ini simulasi ${term("What-if", "What-if")}, bukan prediksi dampak kebijakan.</p></header>
    <div class="grid-sim">
      <section class="card sticky" aria-labelledby="ctl-title"><h2 id="ctl-title" style="font-size:1.2rem;margin-bottom:14px">Atur skenario</h2>
        <div class="stack">
          <div class="field"><label for="sim-prov">Provinsi</label><select class="select" id="sim-prov"><option value="">Pilih provinsi</option>${names.map((n) => html`<option value="${n}" ${n === S.get("sel") ? raw("selected") : ""}>${n}</option>`)}</select></div>
          ${SLIDERS.map((s) => html`<div class="range-row"><div class="range-head"><label for="sl-${s.key}">${s.label}</label><output id="o-${s.key}" for="sl-${s.key}">0 ${s.unit}</output></div>
            <input type="range" id="sl-${s.key}" data-key="${s.key}" min="${s.min}" max="${s.max}" step="${s.step}" value="0"><div class="hint">${s.hint}</div></div>`)}
          <div><div class="small" style="font-weight:700;margin-bottom:6px">Contoh isian <span class="muted" style="font-weight:400">(bukan anjuran)</span></div>
            <div class="chips" id="sim-presets">${PRESETS.map(([l], i) => html`<button type="button" data-preset="${i}">${l}</button>`)}</div></div>
          <div class="row"><button class="btn primary" type="button" id="run">Jalankan simulasi</button><button class="btn" type="button" id="reset">Atur ulang</button></div>
        </div></section>
      <div id="out"><div class="empty"><b>Belum ada hasil</b>Pilih provinsi, atur geser di kiri, lalu tekan Jalankan simulasi.</div></div>
    </div>`.s;

  const $ = (s) => root.querySelector(s);
  const prov = () => $("#sim-prov").value;

  function syncOutputs() {
    SLIDERS.forEach((s) => {
      const v = local.params[s.key];
      $(`#sl-${s.key}`).value = v;
      $(`#o-${s.key}`).textContent = `${s.key === "tpak" && v > 0 ? "+" : ""}${nf(v, s.step < 1 ? 1 : 0)} ${s.unit}`;
    });
  }

  function slotTable() {
    const a = local.slots.A, b = local.slots.B;
    if (!a || !b) return "";
    const row = (label, f) => html`<tr><th scope="row">${label}</th><td>${f(a)}</td><td>${f(b)}</td></tr>`;
    return html`<section class="card"><div class="card-head"><div><h2>Bandingkan skenario A dan B</h2><p>Skenario yang disimpan pada provinsi yang sama.</p></div></div>
      <div class="table-wrap"><table><thead><tr><th></th><th>Skenario A</th><th>Skenario B</th></tr></thead><tbody>
        ${row("Provinsi", (x) => x.provinsi)}
        ${row("UMP naik", (x) => nf(x.skenario.ump_pct, 1) + "%")}${row("Lama sekolah", (x) => "+" + nf(x.skenario.rls, 1) + " tahun")}
        ${row("IPM", (x) => "+" + nf(x.skenario.ipm, 1))}${row("TPAK", (x) => signed(x.skenario.tpak, 1) + " poin")}
        ${row("Skor sesudah", (x) => html`<b class="num">${nf(x.sesudah.itpk, 1)}</b> (${signed(x.selisih, 1)})`)}
        ${row("Status", (x) => badge(x.sesudah.status))}${row("Peringkat", (x) => `${x.sebelum.peringkat} menjadi ${x.sesudah.peringkat}`)}
        ${row("Peringatan dini", (x) => x.peringatan.length ? `${x.peringatan.length} peringatan` : "Tidak ada")}
      </tbody></table></div></section>`;
  }

  function renderResult() {
    const r = local.result;
    const warns = r.peringatan.length
      ? r.peringatan.map((w) => html`<div class="callout ${w.level === "Siaga" ? "danger" : "warn"}" role="alert"><b>${w.level}: ${w.pemicu}</b>${w.pesan}</div>`)
      : html`<div class="callout"><b>Tidak ada peringatan dini</b>Skenario ini tidak memicu aturan peringatan yang kami pakai.</div>`;
    const a = r.asosiasi_ump;
    const assoc = a
      ? html`Secara historis, kenaikan UMP ${nf(r.skenario.ump_pct, 1)}% berasosiasi dengan TPT sekitar <b>${signed(a.efek_poin, 2)} poin</b> (rentang kepercayaan ${signed(a.ci[0], 2)} sampai ${signed(a.ci[1], 2)}; p = ${nf(a.p, 3)}). ${a.catatan}`
      : html`Naikkan UMP untuk melihat asosiasi historisnya dengan TPT.`;
    const others = Object.entries(r.asosiasi_lain).map(([k, v]) => `${meta.indikator[k].short}: ${v.signifikan ? "signifikan" : "belum signifikan"} (p = ${nf(v.p, 3)})`).join("; ");
    mount($("#out"), html`
      <section class="card" aria-labelledby="res-title"><div class="card-head"><div><h2 id="res-title">${r.provinsi}</h2><p>Skor ITPK sebelum dan sesudah skenario</p></div>
          <div class="slot noprint"><button class="btn sm" type="button" data-slot="A">Simpan sebagai A</button><button class="btn sm" type="button" data-slot="B">Simpan sebagai B</button></div></div>
        <div class="compare"><div style="text-align:center"><div class="small muted">Sebelum</div>${raw(gauge(r.sebelum.itpk, { label: "Skor sebelum" }))}${badge(r.sebelum.status)}</div>
          <div style="text-align:center"><div class="arrow" aria-hidden="true">\u2192</div><div class="delta num" style="color:${r.selisih > 0.05 ? "var(--rust)" : r.selisih < -0.05 ? "var(--teal)" : "var(--ink2)"}">${signed(r.selisih, 1)}</div><div class="tiny muted">poin</div></div>
          <div style="text-align:center"><div class="small muted">Sesudah</div>${raw(gauge(r.sesudah.itpk, { label: "Skor sesudah" }))}${badge(r.sesudah.status)}</div></div>
        <div class="kpis" style="margin-top:18px"><div class="kpi"><div class="k">Peringkat nasional</div><div class="v">${r.sebelum.peringkat} \u2192 ${r.sesudah.peringkat}</div></div>
          <div class="kpi"><div class="k">Status</div><div class="v">${r.sebelum.status} \u2192 ${r.sesudah.status}</div></div></div></section>
      <section class="card" aria-labelledby="warn-title"><h2 id="warn-title" style="font-size:1.15rem;margin-bottom:12px">Peringatan dini</h2><div class="stack">${warns}</div>
        <p class="tiny muted" style="margin-top:10px">Ambang peringatan adalah usulan awal tim dan perlu dikalibrasi.</p></section>
      <section class="card" aria-labelledby="tpt-title"><h2 id="tpt-title" style="font-size:1.15rem;margin-bottom:4px">Pengangguran terbuka (TPT)</h2>
        <p class="muted small">TPT ${r.tpt.nilai_2025 !== null ? nf(r.tpt.nilai_2025, 2) + "%" : ""} pada 2025. Garis putus-putus adalah baseline 2026 (nilai tahun ini) dengan rentang galat historis plus minus ${nf(r.tpt.rentang, 2)} poin.</p>
        ${local.trend ? raw(lineBand(local.trend.tahun, local.trend.tpt, r.tpt.baseline_2026, r.tpt.rentang)) : skeleton(3)}
        <div class="callout warn small"><b>Bukan dampak skenario</b>${r.tpt.catatan}</div></section>
      <section class="card detail-only" aria-labelledby="as-title"><h2 id="as-title" style="font-size:1.15rem;margin-bottom:8px">Asosiasi historis dengan TPT</h2><p>${assoc}</p><p class="small muted">${others}.</p></section>
      <section class="card" aria-labelledby="why-title"><h2 id="why-title" style="font-size:1.15rem;margin-bottom:8px">Mengapa arah skor begitu?</h2>
        <p class="small">Arah mengikuti definisi indeks, bukan temuan sebab-akibat. Skor ITPK memberi bobot pada TPT (0,35), lama sekolah (0,15), IPM (0,10), ln UMP (0,15), kebalikan TPAK (0,15), dan Gini (0,10). Kenaikan UMP, lama sekolah, dan IPM menaikkan skor karena menandakan lebih banyak pencari kerja terkualifikasi per kursi formal; kenaikan TPAK menurunkannya.</p></section>
      ${slotTable()}`);
  }

  async function run() {
    const name = prov();
    if (!name) { toast("Pilih provinsi terlebih dahulu.", "err"); $("#sim-prov").focus(); return; }
    local.ctl?.abort("cancel");
    local.ctl = new AbortController();
    const btn = $("#run");
    btn.disabled = true; btn.textContent = "Menghitung...";
    mount($("#out"), html`<section class="card" aria-busy="true">${skeleton(6)}</section>`);
    try {
      const [r, d] = await Promise.all([
        api.post("/api/simulate", { provinsi: name, ...local.params }, { signal: local.ctl.signal }),
        local.trend?.nama === name ? Promise.resolve(local.trend) : api.get(`/api/provinces/${encodeURIComponent(name)}`).then((x) => ({ nama: name, ...x.tren })),
      ]);
      if (!alive) return;
      local.result = r;
      local.trend = d;
      S.set("scenario", { provinsi: name, ...local.params });
      S.set("sel", name);
      renderResult();
    } catch (e) {
      if (e.kind === "cancel" || !alive) return;
      mount($("#out"), errorState("Simulasi gagal", e.message));
      $("#out [data-retry]").addEventListener("click", run);
    } finally {
      btn.disabled = false; btn.textContent = "Jalankan simulasi";
    }
  }

  root.addEventListener("input", (e) => {
    const k = e.target.dataset?.key;
    if (k) { local.params[k] = Number(e.target.value); syncOutputs(); }
  });
  root.addEventListener("click", (e) => {
    const p = e.target.closest("[data-preset]");
    if (p) { local.params = { ...PRESETS[Number(p.dataset.preset)][1] }; syncOutputs(); return; }
    const sl = e.target.closest("[data-slot]");
    if (sl && local.result) { local.slots[sl.dataset.slot] = local.result; toast(`Disimpan sebagai skenario ${sl.dataset.slot}.`); renderResult(); }
  });
  $("#run").addEventListener("click", run);
  $("#reset").addEventListener("click", () => {
    local.params = { ...ZERO }; local.result = null; local.slots = {}; S.set("scenario", null); syncOutputs();
    mount($("#out"), html`<div class="empty"><b>Belum ada hasil</b>Pilih provinsi, atur geser di kiri, lalu tekan Jalankan simulasi.</div>`);
  });
  $("#sim-prov").addEventListener("change", (e) => { if (e.target.value) S.set("sel", e.target.value); local.result = null; local.slots = {}; });
  const off = S.on("sel", (n) => { if (alive && n && $("#sim-prov").value !== n) $("#sim-prov").value = n; });
  syncOutputs();
  return () => { alive = false; off(); local.ctl?.abort("cancel"); };
}
