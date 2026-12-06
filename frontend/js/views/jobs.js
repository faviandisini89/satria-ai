import { api } from "../api.js";
import * as S from "../state.js";
import { html, raw, mount, nf, signed, badge, esc } from "../format.js";
import { skeleton, errorState, toast } from "../ui.js";

const JOB_FIELDS = [
  "IT & Software", "Administrasi & Keuangan", "Teknik & Manufaktur",
  "Pemasaran & Penjualan", "Kesehatan", "Pendidikan",
  "Pariwisata & Perhotelan", "Pertanian & Agribisnis", "Logistik & Rantai Pasok",
];
const JOB_CHIPS = [
  "Skill apa yang paling dicari untuk bidang ini?",
  "Bagaimana menyusun CV agar dilirik di provinsi tujuan?",
  "Lebih baik melamar di provinsi asal atau pindah?",
];

function portalLinks(keyword, provinsi) {
  const q = encodeURIComponent(`${keyword} ${provinsi}`);
  const kw = encodeURIComponent(keyword);
  const loc = encodeURIComponent(`${provinsi}, Indonesia`);
  const slug = keyword.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
  return html`
    <div class="row" style="margin-top:10px;gap:6px">
      <a class="btn sm" href="https://karirhub.kemnaker.go.id/lowongan-dalam-negeri?keyword=${q}" target="_blank" rel="noopener noreferrer">Karirhub ↗</a>
      <a class="btn sm" href="https://id.jobstreet.com/id/${slug || "kerja"}-jobs?where=${encodeURIComponent(provinsi)}" target="_blank" rel="noopener noreferrer">JobStreet ↗</a>
      <a class="btn sm" href="https://www.linkedin.com/jobs/search/?keywords=${kw}&location=${loc}" target="_blank" rel="noopener noreferrer">LinkedIn ↗</a>
      <a class="btn sm" href="https://glints.com/id/opportunities/jobs/explore?keyword=${q}" target="_blank" rel="noopener noreferrer">Glints ↗</a>
    </div>`;
}

export async function render(root, ctx) {
  const meta = S.get("meta");
  const names = S.get("provinces").map((p) => p.nama);
  let alive = true;
  let ctl = null;
  let aiCtl = null;
  let chatCtl = null;
  let chatMsgs = [];
  root.innerHTML = html`
    <header class="page-head"><div class="eyebrow">Cari kerja</div><h1>Di mana persaingan kerja lebih longgar?</h1>
      <p>Pilih provinsi asal, pendidikan terakhir, dan bidang pekerjaan yang diminati. Kami menunjukkan tiga provinsi tujuan potensial beserta rekomendasi posisi kerja dari AI dan tautan langsung ke portal lowongan nyata.</p></header>
    <section class="card"><div class="row" style="align-items:flex-end">
      <div class="field" style="min-width:210px;flex:1"><label for="job-prov">Provinsi asal</label><select class="select" id="job-prov"><option value="">Pilih provinsi</option>${names.map((n) => html`<option value="${n}" ${n === S.get("sel") ? raw("selected") : ""}>${n}</option>`)}</select></div>
      <div class="field" style="min-width:190px"><label for="job-edu">Pendidikan terakhir</label><select class="select" id="job-edu">${Object.entries(meta.pendidikan).map(([k, v]) => html`<option value="${k}">${v}</option>`)}</select></div>
      <div class="field" style="min-width:220px;flex:1"><label for="job-field">Bidang pekerjaan</label><select class="select" id="job-field"><option value="">Pilih bidang (opsional)</option>${JOB_FIELDS.map((f) => html`<option value="${f}">${f}</option>`)}<option value="__custom__">Lainnya (ketik sendiri)</option></select></div>
      <div class="field" id="job-field-custom-wrap" style="min-width:200px;flex:1" hidden><label for="job-field-custom">Tulis bidang pekerjaan</label><input class="input" id="job-field-custom" placeholder="Contoh: Desain Grafis" maxlength="120" autocomplete="off"></div>
      <button class="btn primary" type="button" id="go">Cari provinsi & lowongan</button></div></section>
    <div id="out" aria-live="polite"><div class="empty" style="margin-top:20px"><b>Belum ada pencarian</b>Pilih provinsi asal dan pendidikan (isi juga bidang pekerjaan bila ingin rekomendasi posisi dari AI), lalu tekan tombol cari.</div></div>
    <div id="out-ai" aria-live="polite"></div>
    <section class="card" id="job-chat-card" style="margin-top:20px">
      <div class="card-head" style="margin-bottom:10px">
        <div><div class="eyebrow" style="margin-bottom:4px">Konsultasi Karier AI</div><h2 style="font-size:1.3rem">Tanya AI soal pekerjaan & strategi melamar</h2></div>
        <button class="btn sm ghost" type="button" id="job-chat-clear" hidden>Bersihkan</button>
      </div>
      <div class="chat">
        <div class="chips" id="job-chips">${JOB_CHIPS.map((q) => html`<button type="button" data-q="${q}">${q}</button>`)}</div>
        <div class="msgs" id="job-msgs" aria-live="polite"></div>
        <form class="row" id="job-chat-form" style="gap:8px;align-items:center">
          <label class="sr" for="job-chat-in">Pertanyaan konsultasi pekerjaan</label>
          <input class="input" id="job-chat-in" style="flex:1" placeholder="Contoh: Bagaimana cara pindah bidang ke IT dari lulusan SMA?" maxlength="8000" autocomplete="off">
          <button class="btn primary" type="submit" id="job-chat-send">Kirim</button>
        </form>
      </div>
    </section>`.s;
  const $ = (s) => root.querySelector(s);

  async function searchAI(asal, pendidikan, bidang) {
    const box = $("#out-ai");
    if (!bidang || bidang.length < 2) {
      mount(box, html`<section class="card" style="margin-top:20px"><div class="row" style="justify-content:space-between;align-items:center"><div><b>Ingin rekomendasi posisi & tautan lowongan AI?</b><p class="small muted" style="margin:4px 0 0">Isi kolom "Bidang pekerjaan diminati" di atas lalu klik Cari lagi.</p></div></div></section>`);
      return;
    }
    aiCtl?.abort("cancel"); aiCtl = new AbortController();
    mount(box, html`<section class="card" aria-busy="true" style="margin-top:20px"><div class="eyebrow" style="margin-bottom:8px">Rekomendasi Posisi & Lowongan (AI)</div>${skeleton(5)}</section>`);
    try {
      const r = await api.post("/api/jobs/recommend", { asal, pendidikan, bidang }, { signal: aiCtl.signal });
      if (!alive) return;
      const h = r.hasil;
      mount(box, html`
        <section class="card" style="margin-top:20px">
          <div class="row" style="justify-content:space-between;align-items:center;margin-bottom:8px">
            <div><div class="eyebrow" style="margin-bottom:4px">Rekomendasi posisi · ${r.bidang}</div><h2 style="font-size:1.3rem">Peluang peran & tautan lowongan nyata</h2></div>
            <span class="chip">${r.sumber === "ai" ? `AI: ${r.model}` : "Aturan baku"}</span>
          </div>
          ${r.pemberitahuan ? html`<div class="callout warn small" style="margin-bottom:12px">${r.pemberitahuan}</div>` : ""}
          <p>${h.ringkasan}</p>
          <div class="pillars" style="margin-top:14px">
            ${h.rekomendasi_posisi.map((item) => html`
              <article class="pillar" style="border-top-color:var(--teal)">
                <div class="tiny muted">${item.provinsi_cocok}</div>
                <h4 style="font-size:1.1rem;margin-top:2px">${item.posisi}</h4>
                <p class="small" style="margin:8px 0">${item.alasan}</p>
                <div class="row" style="gap:6px;margin-bottom:6px">${item.keterampilan.map((k) => html`<span class="chip">${k}</span>`)}</div>
                ${portalLinks(item.kata_kunci || item.posisi, item.provinsi_cocok)}
              </article>
            `)}
          </div>
          <div class="callout" style="margin-top:14px"><b>Tips melamar</b>${h.tips_lamaran}</div>
          <p class="tiny muted" style="margin:10px 0 0">Posisi disusun berdasarkan profil provinsi tujuan dan bidang Anda; klik tombol portal untuk melihat lowongan aktif nyata.</p>
        </section>
      `);
    } catch (e) {
      if (e.kind === "cancel" || !alive) return;
      mount(box, errorState("Rekomendasi posisi gagal dimuat", e.message));
      box.querySelector("[data-retry]")?.addEventListener("click", () => searchAI(asal, pendidikan, bidang));
    }
  }

  const getField = () => ($("#job-field").value === "__custom__" ? $("#job-field-custom").value.trim() : $("#job-field").value);

  async function search() {
    const asal = $("#job-prov").value;
    if (!asal) { toast("Pilih provinsi asal terlebih dahulu.", "err"); $("#job-prov").focus(); return; }
    const pendidikan = $("#job-edu").value;
    const bidang = getField();
    ctl?.abort("cancel"); ctl = new AbortController();
    const btn = $("#go"); btn.disabled = true; btn.textContent = "Mencari...";
    mount($("#out"), html`<section class="card" aria-busy="true" style="margin-top:20px">${skeleton(5)}</section>`);
    try {
      const d = await api.post("/api/mobility", { asal, pendidikan }, { signal: ctl.signal });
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
      searchAI(asal, pendidikan, bidang);
    } catch (e) {
      if (e.kind === "cancel" || !alive) return;
      mount($("#out"), errorState("Pencarian gagal", e.message));
      $("#out [data-retry]").addEventListener("click", search);
    } finally { btn.disabled = false; btn.textContent = "Cari provinsi & lowongan"; }
  }
  function renderChat(typing = false) {
    const log = $("#job-msgs");
    $("#job-chat-clear").hidden = chatMsgs.length === 0;
    mount(log, html`
      ${chatMsgs.map((m) => html`<div class="msg ${m.role === "user" ? "user" : m.err ? "err" : "ai"}">${m.content}${m.note ? html`<small>${m.note}</small>` : ""}</div>`)}
      ${typing ? html`<div class="msg ai"><span class="typing"><i></i><i></i><i></i></span></div>` : ""}
    `);
    log.scrollTop = log.scrollHeight;
  }

  async function sendChat(text) {
    const q = (text ?? $("#job-chat-in").value).trim();
    if (!q) return;
    const asal = $("#job-prov").value;
    if (!asal) { toast("Pilih provinsi asal terlebih dahulu untuk memulai konsultasi.", "err"); $("#job-prov").focus(); return; }
    const pendidikan = $("#job-edu").value;
    const bidang = getField();
    $("#job-chat-in").value = "";
    chatMsgs.push({ role: "user", content: q });
    renderChat(true);
    chatCtl?.abort("cancel"); chatCtl = new AbortController();
    const btn = $("#job-chat-send"); btn.disabled = true;
    try {
      const payload = chatMsgs.filter((m) => !m.err).map(({ role, content }) => ({ role, content }));
      const r = await api.post("/api/jobs/chat", { asal, pendidikan, bidang, pesan: payload }, { signal: chatCtl.signal });
      if (!alive) return;
      const note = [r.sumber === "ai" ? `AI: ${r.model}` : "Aturan baku", r.pemberitahuan].filter(Boolean).join(" · ");
      chatMsgs.push({ role: "assistant", content: r.balasan, note });
      renderChat(false);
    } catch (e) {
      if (e.kind === "cancel" || !alive) return;
      chatMsgs.push({ role: "assistant", content: e.message || "Gagal menghubungi AI.", err: true });
      renderChat(false);
    } finally { btn.disabled = false; }
  }

  $("#go").addEventListener("click", search);
  $("#job-field").addEventListener("change", () => {
    const custom = $("#job-field").value === "__custom__";
    $("#job-field-custom-wrap").hidden = !custom;
    if (custom) $("#job-field-custom").focus();
  });
  $("#job-field-custom").addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); search(); } });
  $("#job-prov").addEventListener("change", (e) => { if (e.target.value) S.set("sel", e.target.value); });
  $("#job-chat-form").addEventListener("submit", (e) => { e.preventDefault(); sendChat(); });
  $("#job-chips").addEventListener("click", (e) => { const b = e.target.closest("[data-q]"); if (b) sendChat(b.dataset.q); });
  $("#job-chat-clear").addEventListener("click", () => { chatMsgs = []; renderChat(false); });
  root.addEventListener("click", (e) => { const o = e.target.closest("[data-open]"); if (o) { S.set("sel", o.dataset.open); ctx.go("peta"); } });
  const off = S.on("sel", (n) => { if (alive && n) $("#job-prov").value = n; });
  return () => { alive = false; off(); ctl?.abort("cancel"); aiCtl?.abort("cancel"); chatCtl?.abort("cancel"); };
}
