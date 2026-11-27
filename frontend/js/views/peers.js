import { api } from "../api.js";
import * as S from "../state.js";
import { html, raw, mount, nf, signed, badge } from "../format.js";
import { meter } from "../charts.js";
import { term, skeleton, errorState } from "../ui.js";

export async function render(root, ctx) {
  const names = S.get("provinces").map((p) => p.nama);
  let alive = true;
  root.innerHTML = html`
    <header class="page-head"><div class="eyebrow">Provinsi sejenis</div><h1>Siapa yang menghadapi masalah serupa?</h1>
      <p>Tiga provinsi dengan enam indikator paling mirip, tanpa memandang jarak geografis. Berguna untuk mencari praktik yang bisa dipelajari. Kemiripan dihitung dengan jarak Euclidean pada nilai terstandarisasi.</p></header>
    <section class="card"><div class="row"><div class="field" style="min-width:260px;flex:1;max-width:380px"><label for="peer-prov">Provinsi</label>
      <select class="select" id="peer-prov"><option value="">Pilih provinsi</option>${names.map((n) => html`<option value="${n}" ${n === S.get("sel") ? raw("selected") : ""}>${n}</option>`)}</select></div></div></section>
    <div id="out" aria-live="polite"></div>`.s;
  const $ = (s) => root.querySelector(s);

  async function load() {
    const name = $("#peer-prov").value;
    if (!name) { mount($("#out"), html`<div class="empty" style="margin-top:20px"><b>Pilih provinsi</b>Tiga provinsi sejenis dan tabel perbandingan akan tampil di sini.</div>`); return; }
    mount($("#out"), html`<section class="card" aria-busy="true" style="margin-top:20px">${skeleton(6)}</section>`);
    try {
      const d = await api.get(`/api/peers/${encodeURIComponent(name)}`);
      if (!alive || $("#peer-prov").value !== name) return;
      const rows = [d.asal, ...d.sejenis];
      const valid = rows.map((r) => r.perubahan_tpt).filter((v) => v !== null);
      const best = valid.length ? Math.min(...valid) : null;
      mount($("#out"), html`
        <div class="pillars" style="margin-top:20px">${d.sejenis.map((p) => html`<article class="pillar" style="border-top-color:var(--teal)">
          <div class="row" style="justify-content:space-between;align-items:center"><h4>${p.nama}</h4>${badge(p.status)}</div>
          <div class="num" style="font-size:2rem;font-weight:600">${nf(p.itpk, 0)} <span class="small muted" style="font-family:var(--sans)">skor ITPK</span></div>
          <div class="small muted" style="margin:6px 0 4px">Kemiripan ${nf(p.kemiripan, 0)}%</div>${raw(meter(p.kemiripan, "var(--teal)"))}
          <p class="small" style="margin-top:10px">Selisih skor dengan ${d.asal.nama}: <b>${signed(p.itpk - d.asal.itpk, 1)}</b> poin. ${p.perubahan_tpt === null ? "Tren TPT tidak sebanding." : `TPT 2021 ke 2025: ${signed(p.perubahan_tpt, 2)} poin.`}</p>
          <button class="btn sm" type="button" data-open="${p.nama}">Buka rapor</button></article>`)}</div>
        <section class="card"><div class="card-head"><div><h2>Perbandingan langsung</h2><p>Provinsi pilihan dan tiga provinsi sejenis</p></div></div>
          <div class="table-wrap"><table><thead><tr><th>Provinsi</th><th class="n">Skor ITPK</th><th>Status</th><th class="n">${term("TPT")} %</th><th class="n">${term("RLS")}</th><th class="n">${term("UMP")} (juta)</th><th class="n">${term("Gini")}</th><th class="n">Perubahan TPT 2021 ke 2025</th></tr></thead><tbody>
            ${rows.map((r, i) => html`<tr class="${i === 0 ? "sel" : ""}"><td><b>${r.nama}</b>${i === 0 ? " (dipilih)" : ""}</td><td class="n">${nf(r.itpk, 1)}</td><td>${badge(r.status)}</td><td class="n">${nf(r.tpt, 2)}</td><td class="n">${nf(r.rls, 2)}</td><td class="n">${nf(r.ump, 2)}</td><td class="n">${nf(r.gini, 1)}</td>
              <td class="n">${r.perubahan_tpt === null ? html`<span class="muted">tidak sebanding</span>` : r.perubahan_tpt === best ? html`<b>${signed(r.perubahan_tpt, 2)}</b> (terbaik)` : signed(r.perubahan_tpt, 2)}</td></tr>`)}</tbody></table></div></section>
        <section class="card"><div class="card-head"><div><h2>Cerita sukses nasional</h2><p>Penurunan TPT terbesar 2021 ke 2025, bisa dipelajari praktiknya</p></div></div>
          <div class="kpis">${d.cerita_sukses.map((s) => html`<div class="kpi"><div class="k">${s.nama}</div><div class="v">${signed(s.perubahan, 2)} poin</div></div>`)}</div>
          <p class="small muted" style="margin-top:12px">Data hanya menunjukkan hasil, bukan penyebabnya. Provinsi pemekaran Papua tidak dimasukkan karena datanya tidak sebanding.</p></section>`);
    } catch (e) {
      if (!alive) return;
      mount($("#out"), errorState("Perbandingan gagal dimuat", e.message));
      $("#out [data-retry]").addEventListener("click", load);
    }
  }

  $("#peer-prov").addEventListener("change", (e) => { if (e.target.value) S.set("sel", e.target.value); load(); });
  root.addEventListener("click", (e) => { const o = e.target.closest("[data-open]"); if (o) { S.set("sel", o.dataset.open); ctx.go("peta"); } });
  const off = S.on("sel", (n) => { if (alive && n && $("#peer-prov").value !== n) { $("#peer-prov").value = n; load(); } });
  await load();
  return () => { alive = false; off(); };
}
