import { api } from "../api.js";
import * as S from "../state.js";
import { html, raw, mount, nf, signed, badge } from "../format.js";
import { skeleton, errorState, toast } from "../ui.js";

export async function render(root, ctx) {
  const meta = S.get("meta");
  const names = S.get("provinces").map((p) => p.nama);
  let alive = true;
  let ctl = null;
  root.innerHTML = html`
    <header class="page-head"><div class="eyebrow">Cari kerja</div><h1>Di mana persaingan kerja lebih longgar?</h1>
      <p>Pilih provinsi asal dan pendidikan terakhir. Kami menunjukkan tiga provinsi dengan persaingan lebih longgar dan upah minimum setara atau lebih tinggi. Ini gambaran makro untuk merencanakan mobilitas, bukan daftar lowongan.</p></header>
    <section class="card"><div class="row">
      <div class="field" style="min-width:240px;flex:1"><label for="job-prov">Provinsi asal</label><select class="select" id="job-prov"><option value="">Pilih provinsi</option>${names.map((n) => html`<option value="${n}" ${n === S.get("sel") ? raw("selected") : ""}>${n}</option>`)}</select></div>
      <div class="field" style="min-width:200px"><label for="job-edu">Pendidikan terakhir</label><select class="select" id="job-edu">${Object.entries(meta.pendidikan).map(([k, v]) => html`<option value="${k}">${v}</option>`)}</select></div>
      <button class="btn primary" type="button" id="go">Cari provinsi tujuan</button></div></section>
    <div id="out" aria-live="polite"><div class="empty" style="margin-top:20px"><b>Belum ada pencarian</b>Pilih provinsi asal dan pendidikan, lalu tekan Cari provinsi tujuan.</div></div>`.s;
  const $ = (s) => root.querySelector(s);

  async function search() {
    const asal = $("#job-prov").value;
    if (!asal) { toast("Pilih provinsi asal terlebih dahulu.", "err"); $("#job-prov").focus(); return; }
    ctl?.abort("cancel"); ctl = new AbortController();
    const btn = $("#go"); btn.disabled = true; btn.textContent = "Mencari...";
    mount($("#out"), html`<section class="card" aria-busy="true" style="margin-top:20px">${skeleton(5)}</section>`);
    try {
      const d = await api.post("/api/mobility", { asal, pendidikan: $("#job-edu").value }, { signal: ctl.signal });
      if (!alive) return;
      const o = d.asal;
      mount($("#out"), html`
        <section class="card" style="margin-top:20px"><div class="row" style="justify-content:space-between;align-items:center"><div><div class="eyebrow" style="margin-bottom:4px">Provinsi asal</div><h2>${o.nama}</h2></div>${badge(o.status)}</div>
          <p style="margin-top:10px">Persaingan kerja di ${o.nama} tergolong <b>${o.status.toLowerCase()}</b>: skor ${nf(o.itpk, 0)} dari 100, peringkat ${o.peringkat} dari ${meta.jumlah_provinsi} (1 = paling ketat). Pendidikan terakhir yang dipilih: ${d.pendidikan}.</p></section>
        ${d.tujuan.length ? html`<div class="pillars" style="margin-top:20px">${d.tujuan.map((q, i) => html`<article class="pillar" style="border-top-color:var(--teal)"><div class="tiny muted">Pilihan ${i + 1}</div><h4 style="font-size:1.25rem">${q.nama}</h4>
          <div class="row" style="align-items:center;margin:8px 0">${badge(q.status)}<span class="num" style="font-size:1.6rem;font-weight:600">${nf(q.itpk, 0)}</span></div>
          <dl><div><dt>Selisih skor</dt><dd>${signed(q.itpk - o.itpk, 1)} poin dibanding ${o.nama}</dd></div><div><dt>Upah minimum</dt><dd>${nf(q.ump, 2)} juta rupiah (${signed(q.ump - o.ump, 2)} dibanding asal)</dd></div><div><dt>Alasan</dt><dd>${q.alasan}</dd></div></dl>
          <button class="btn sm" type="button" data-open="${q.nama}" style="margin-top:12px">Lihat rapor</button></article>`)}</div>`
          : html`<div class="empty" style="margin-top:20px"><b>Tidak ada provinsi yang lebih longgar</b>Persaingan di ${o.nama} sudah termasuk yang paling longgar menurut aturan ini. Tinjau rapor provinsi asal untuk memahami kondisinya.</div>`}
        <section class="card"><h2 style="font-size:1.1rem;margin-bottom:8px">Yang perlu diingat</h2><ul class="small" style="margin:0;padding-left:1.2em">${d.catatan.map((n) => html`<li>${n}</li>`)}</ul></section>`);
    } catch (e) {
      if (e.kind === "cancel" || !alive) return;
      mount($("#out"), errorState("Pencarian gagal", e.message));
      $("#out [data-retry]").addEventListener("click", search);
    } finally { btn.disabled = false; btn.textContent = "Cari provinsi tujuan"; }
  }
  $("#go").addEventListener("click", search);
  $("#job-prov").addEventListener("change", (e) => { if (e.target.value) S.set("sel", e.target.value); });
  root.addEventListener("click", (e) => { const o = e.target.closest("[data-open]"); if (o) { S.set("sel", o.dataset.open); ctx.go("peta"); } });
  const off = S.on("sel", (n) => { if (alive && n) $("#job-prov").value = n; });
  return () => { alive = false; off(); ctl?.abort("cancel"); };
}
