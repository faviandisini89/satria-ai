import { api } from "../api.js";
import * as S from "../state.js";
import { html, raw, mount, nf, esc } from "../format.js";
import { term, errorState, toast, downloadBlob, copyText } from "../ui.js";

const slug = (s) => s.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");

export async function render(root, ctx) {
  const meta = S.get("meta");
  const names = S.get("provinces").map((p) => p.nama);
  const local = { res: null, ctl: null, timer: null, chat: [], chatBusy: false, chatCtl: null, chatFor: null, pdfBusy: false };
  let alive = true;

  root.innerHTML = html`
    <header class="page-head"><div class="eyebrow">Rekomendasi AI</div><h1>Dari angka ke draf kebijakan</h1>
      <p>Copilot membaca angka provinsi, kerangka ${term("SATRIA 3K")}, dan hasil simulasi bila ada, lalu menyusun diagnosis, rencana aksi, dan peringatan. Setiap angka dalam jawaban diperiksa terhadap data sebelum ditampilkan.</p></header>
    <div class="grid-ai">
      <div>
        <section class="card" aria-labelledby="gen-title"><h2 id="gen-title" style="font-size:1.2rem;margin-bottom:14px">Buat analisis</h2>
          <div class="stack">
            <div class="field"><label for="ai-prov">Provinsi</label><select class="select" id="ai-prov"><option value="">Pilih provinsi</option>${names.map((n) => html`<option value="${n}" ${n === S.get("sel") ? raw("selected") : ""}>${n}</option>`)}</select></div>
            <label style="display:flex;gap:10px;align-items:flex-start;font-weight:400;min-height:44px" id="scen-label"><input type="checkbox" id="use-scen" style="width:22px;height:22px;margin-top:2px;accent-color:var(--teal)"><span id="scen-text"></span></label>
            ${meta.ai.aktif
              ? html`<div class="callout"><b>Gemini aktif (${meta.ai.model})</b>Jawaban AI divalidasi: angka harus ada di data, instansi harus dari daftar yang diizinkan.</div>`
              : html`<div class="callout warn"><b>AI belum diaktifkan di server</b>Rekomendasi tetap dibuat dengan aturan baku per klaster. Isi GEMINI_API_KEY di berkas .env untuk mengaktifkan AI.</div>`}
            <button class="btn primary" type="button" id="gen"><svg aria-hidden="true"><use href="#i-spark"/></svg><span>Buat analisis dan rekomendasi</span></button>
          </div></section>
        <div id="out" aria-live="polite"></div>
        <section class="card noprint" id="history-card" hidden><h2 style="font-size:1.1rem;margin-bottom:10px">Riwayat analisis</h2><div class="stack" id="history"></div></section>
      </div>
      <aside class="sticky noprint"><section class="card chat" aria-labelledby="chat-title">
        <div><h2 id="chat-title" style="font-size:1.15rem">Tanya Copilot</h2><p class="small muted" id="chat-sub">Pilih provinsi untuk memulai.</p></div>
        <div class="msgs" id="msgs" role="log" aria-live="polite" aria-label="Percakapan"></div>
        <div class="chips" id="suggest"></div>
        <form id="chat-form" class="stack"><div class="field"><label class="sr" for="chat-input">Pertanyaan</label>
          <textarea class="textarea" id="chat-input" maxlength="800" rows="2" placeholder="Tulis pertanyaan tentang provinsi ini"></textarea>
          <div class="row" style="justify-content:space-between;align-items:center"><span class="tiny muted" id="count">0/800</span><button class="btn primary sm" type="submit" id="send">Kirim</button></div></div></form>
        <p class="tiny muted">Jawaban AI bisa keliru. Periksa angka penting sebelum dipakai dalam dokumen resmi.</p>
      </section></aside>
    </div>`.s;

  const $ = (s) => root.querySelector(s);
  const prov = () => $("#ai-prov").value;
  const scenarioFor = (n) => {
    const sc = S.get("scenario");
    return sc && sc.provinsi === n ? { ump_pct: sc.ump_pct, rls: sc.rls, ipm: sc.ipm, tpak: sc.tpak } : null;
  };

  function syncScenario() {
    const sc = scenarioFor(prov());
    const box = $("#use-scen");
    box.disabled = !sc;
    box.checked = !!sc && box.checked;
    $("#scen-text").innerHTML = sc
      ? html`<b>Sertakan hasil simulasi terakhir</b><br><span class="small muted">UMP +${nf(sc.ump_pct, 1)}%, lama sekolah +${nf(sc.rls, 1)} tahun, IPM +${nf(sc.ipm, 1)}, TPAK ${sc.tpak >= 0 ? "+" : ""}${nf(sc.tpak, 1)} poin.</span>`.s
      : html`<b>Sertakan hasil simulasi</b><br><span class="small muted">Belum ada simulasi untuk provinsi ini. Jalankan di halaman Simulator.</span>`.s;
  }

  function renderHistory() {
    const list = S.loadHistory();
    $("#history-card").hidden = !list.length;
    mount($("#history"), html`${list.map((h) => html`<button type="button" class="btn sm" style="justify-content:flex-start;text-align:left;width:100%" data-hist="${h.id}"><span><b>${h.res.provinsi}</b> <span class="muted small">${new Date(h.ts).toLocaleString("id-ID", { dateStyle: "medium", timeStyle: "short" })} · ${h.res.sumber === "ai" ? "AI" : "Aturan baku"}</span></span></button>`)}`);
  }

  function action(a) {
    return html`<article class="pillar"><h4>${a.pilar}</h4><p style="margin:0">${a.aksi}</p><dl>
      <div><dt>Pelaksana</dt><dd>${a.pelaksana}</dd></div><div><dt>Jangka waktu</dt><dd><span class="chip">${a.jangka_waktu}</span></dd></div>
      <div><dt>Sumber pendanaan</dt><dd>${a.sumber_pendanaan}</dd></div><div><dt>Risiko</dt><dd>${a.risiko}</dd></div>
      <div><dt>Pemantauan</dt><dd>${a.indikator_pemantauan}</dd></div><div><dt>Dasar data</dt><dd>${a.dasar_data}</dd></div></dl></article>`;
  }

  function renderBrief() {
    const r = local.res, b = r.brief;
    const sc = r.skenario;
    const srcChips = r.sumber === "ai"
      ? html`<span class="badge aman">Disusun oleh AI (${r.model})</span><span class="chip">${nf(r.validasi.angka_diperiksa, 0)} angka cocok dengan data</span><span class="chip detail-only">Percobaan ${r.percobaan}</span>`
      : html`<span class="badge waspada">Aturan baku, tanpa AI</span>`;
    mount($("#out"), html`
      <div class="card doc" id="brief-card">
        <div class="src">${srcChips}<span class="chip">${nf(r.latensi_ms / 1000, 1)} detik</span></div>
        ${r.pemberitahuan ? html`<div class="callout warn" role="status" style="margin-bottom:14px"><b>Catatan sistem</b>${r.pemberitahuan}
          ${meta.ai.aktif ? raw(`<div style="margin-top:8px"><button class="btn sm" type="button" data-regen>Coba AI lagi</button></div>`) : ""}</div>` : ""}
        ${r.validasi.masalah?.length ? html`<details class="detail-only" style="margin:0 0 14px"><summary>Masalah validasi terakhir</summary><ul>${r.validasi.masalah.map((m) => html`<li class="small">${m}</li>`)}</ul></details>` : ""}
        <div class="row noprint" style="margin-bottom:6px"><button class="btn sm primary" type="button" id="pdf"><svg aria-hidden="true"><use href="#i-download"/></svg><span>Unduh PDF</span></button>
          <button class="btn sm" type="button" id="md">Unduh Markdown</button><button class="btn sm" type="button" id="copy">Salin teks</button><button class="btn sm ghost" type="button" id="print">Cetak</button></div>
        <h2>Draf Policy Brief: ${r.provinsi}</h2>
        <h3>Ringkasan eksekutif</h3><p>${b.ringkasan_eksekutif}</p>
        <h3>Diagnosis akar masalah</h3><div class="callout"><b>${b.diagnosis.tipe}</b>${b.diagnosis.penjelasan}</div>
        <div class="table-wrap" style="margin-top:10px"><table><thead><tr><th>Indikator</th><th>Nilai</th><th>Pembanding</th></tr></thead><tbody>
          ${b.diagnosis.bukti_data.map((e) => html`<tr><td><b>${e.indikator}</b></td><td>${e.nilai}</td><td>${e.pembanding}</td></tr>`)}</tbody></table></div>
        ${sc ? html`<h3>Skenario yang diuji</h3><p>UMP +${nf(sc.ump_pct, 1)}%, lama sekolah +${nf(sc.rls, 1)} tahun, IPM +${nf(sc.ipm, 1)}, TPAK ${sc.tpak >= 0 ? "+" : ""}${nf(sc.tpak, 1)} poin.</p>` : ""}
        <h3>Rencana aksi SATRIA 3K</h3><div class="pillars">${b.matriks_3k.map(action)}</div>
        <h3>Analisis SWOT</h3><div class="swot">${[["kekuatan", "Kekuatan"], ["kelemahan", "Kelemahan"], ["peluang", "Peluang"], ["ancaman", "Ancaman"]].map(([k, t]) => html`<div><h4>${t}</h4><ul>${b.swot[k].map((x) => html`<li>${x}</li>`)}</ul></div>`)}</div>
        ${b.peringatan_dini.length ? html`<h3>Peringatan dini</h3><div class="stack">${b.peringatan_dini.map((w) => html`<div class="callout ${w.level === "MERAH" ? "danger" : "warn"}" role="alert"><b>${w.level}: ${w.pemicu}</b>${w.pesan}</div>`)}</div>` : ""}
        <h3>Catatan keterbatasan</h3><p class="small muted">${b.catatan_keterbatasan}</p>
        <p class="tiny muted">Draf perlu diperiksa pejabat teknis sebelum dipakai.</p>
      </div>`);
  }

  async function generate() {
    const name = prov();
    if (!name) { toast("Pilih provinsi terlebih dahulu.", "err"); $("#ai-prov").focus(); return; }
    local.ctl?.abort("cancel");
    local.ctl = new AbortController();
    const btn = $("#gen"), label = btn.querySelector("span");
    btn.disabled = true; label.textContent = "Sedang menyusun...";
    const started = Date.now();
    const tick = () => {
      const s = Math.round((Date.now() - started) / 1000);
      const el = $("#wait"); if (el) el.textContent = `${s} detik`;
    };
    mount($("#out"), html`<div class="card" aria-busy="true"><h2 style="font-size:1.2rem;margin-bottom:6px">${meta.ai.aktif ? "Menunggu analisis dari Gemini" : "Menyusun rekomendasi"}</h2>
      <p class="muted small">${meta.ai.aktif ? "Server mengirim data provinsi ke Gemini, lalu memeriksa angka dan format jawabannya. Biasanya 10 sampai 40 detik. Bila gagal, rekomendasi aturan baku ditampilkan." : "Menyusun dari aturan baku per klaster."} Berjalan <span id="wait">0 detik</span>.</p>
      <div class="progress" role="progressbar" aria-label="Menyusun rekomendasi" aria-valuetext="Sedang berjalan"><i></i></div>
      <div class="row" style="margin-top:14px"><button class="btn sm" type="button" id="cancel">Batalkan</button></div></div>`);
    local.timer = setInterval(tick, 1000);
    $("#cancel").addEventListener("click", () => local.ctl.abort("cancel"));
    try {
      const body = { provinsi: name, skenario: $("#use-scen").checked ? scenarioFor(name) : null };
      const res = await api.post("/api/copilot/brief", body, { signal: local.ctl.signal, timeout: 170000 });
      if (!alive) return;
      local.res = res;
      S.saveHistory({ id: `${name}-${Date.now()}`, ts: Date.now(), res });
      renderBrief();
      renderHistory();
      $("#brief-card").scrollIntoView({ block: "start", behavior: "smooth" });
    } catch (e) {
      if (!alive) return;
      if (e.kind === "cancel") { mount($("#out"), html`<div class="callout"><b>Dibatalkan</b>Pembuatan analisis dihentikan.</div>`); return; }
      mount($("#out"), errorState("Analisis gagal dibuat", e.message));
      $("#out [data-retry]").addEventListener("click", generate);
    } finally {
      clearInterval(local.timer);
      btn.disabled = false; label.textContent = "Buat analisis dan rekomendasi";
    }
  }

  async function exportPdf(btn) {
    if (local.pdfBusy || !local.res) return;
    local.pdfBusy = true;
    const label = btn.querySelector("span"), old = label.textContent;
    btn.disabled = true; label.textContent = "Menyiapkan PDF...";
    try {
      const r = local.res;
      const blob = await api.blob("/api/brief/pdf", { provinsi: r.provinsi, brief: r.brief, sumber: r.sumber, model: r.model, skenario: r.skenario }, { timeout: 60000 });
      downloadBlob(blob, `policy-brief-${slug(r.provinsi)}.pdf`);
      toast("PDF diunduh.");
    } catch (e) {
      toast(`PDF gagal dibuat. ${e.message}`, "err");
    } finally {
      local.pdfBusy = false; btn.disabled = false; label.textContent = old;
    }
  }

  function renderChat() {
    const name = prov();
    $("#chat-sub").textContent = name ? `Pertanyaan tentang ${name}. Jawaban hanya memakai data di aplikasi.` : "Pilih provinsi untuk memulai.";
    const msgs = local.chat.map((m, i) => {
      if (m.role === "user") return `<div class="msg user">${esc(m.content)}</div>`;
      if (m.role === "error") return `<div class="msg err" role="alert">${esc(m.content)}<br><button class="btn sm" type="button" data-chat-retry style="margin-top:8px">Coba lagi</button></div>`;
      const src = m.sumber === "ai" ? `Gemini${m.validasi?.lolos ? ", angka diperiksa" : ""}` : "Aturan baku";
      return `<div class="msg ai">${esc(m.content)}${m.notice ? `<small>${esc(m.notice)}</small>` : ""}<small>${esc(src)}</small></div>`;
    }).join("");
    $("#msgs").innerHTML = msgs + (local.chatBusy ? '<div class="msg ai" aria-label="Copilot sedang mengetik"><span class="typing"><i></i><i></i><i></i></span></div>' : "");
    $("#msgs").scrollTop = $("#msgs").scrollHeight;
    mount($("#suggest"), local.chat.length || !name ? "" : html`${meta.pertanyaan_saran.map((q) => html`<button type="button" data-q="${q}">${q}</button>`)}`);
    $("#send").disabled = local.chatBusy || !name;
  }

  async function ask(text) {
    const name = prov();
    if (!name || local.chatBusy) return;
    const q = text.trim();
    if (!q) return;
    if (local.chatFor !== name) { local.chat = []; local.chatFor = name; }
    local.chat = local.chat.filter((m) => m.role !== "error");
    local.chat.push({ role: "user", content: q });
    local.chatBusy = true;
    renderChat();
    local.chatCtl?.abort("cancel");
    local.chatCtl = new AbortController();
    try {
      const pesan = local.chat.filter((m) => m.role === "user" || m.role === "assistant").map(({ role, content }) => ({ role, content }));
      const res = await api.post("/api/copilot/chat", { provinsi: name, pesan, skenario: $("#use-scen").checked ? scenarioFor(name) : null }, { signal: local.chatCtl.signal, timeout: 120000 });
      if (!alive) return;
      local.chat.push({ role: "assistant", content: res.balasan, sumber: res.sumber, validasi: res.validasi, notice: res.pemberitahuan });
    } catch (e) {
      if (!alive || e.kind === "cancel") return;
      local.chat.push({ role: "error", content: e.message });
    } finally {
      local.chatBusy = false;
      if (alive) renderChat();
    }
  }

  root.addEventListener("click", async (e) => {
    const t = e.target;
    if (t.closest("#gen") || t.closest("[data-regen]")) { generate(); return; }
    const pdf = t.closest("#pdf"); if (pdf) { exportPdf(pdf); return; }
    if (t.closest("#md") && local.res) { downloadBlob(new Blob([local.res.markdown], { type: "text/markdown" }), `policy-brief-${slug(local.res.provinsi)}.md`); return; }
    if (t.closest("#copy") && local.res) { toast((await copyText(local.res.markdown)) ? "Teks disalin." : "Penyalinan diblokir browser. Pilih teks lalu salin manual.", "info"); return; }
    if (t.closest("#print")) { window.print(); return; }
    const h = t.closest("[data-hist]"); if (h) { const e2 = S.loadHistory().find((x) => x.id === h.dataset.hist); if (e2) { local.res = e2.res; $("#ai-prov").value = e2.res.provinsi; S.set("sel", e2.res.provinsi); renderBrief(); } return; }
    const q = t.closest("[data-q]"); if (q) { ask(q.dataset.q); return; }
    if (t.closest("[data-chat-retry]")) { const last = [...local.chat].reverse().find((m) => m.role === "user"); if (last) { local.chat = local.chat.filter((m) => m !== last && m.role !== "error"); ask(last.content); } }
  });
  $("#chat-form").addEventListener("submit", (e) => { e.preventDefault(); const inp = $("#chat-input"); const v = inp.value; inp.value = ""; $("#count").textContent = "0/800"; ask(v); });
  $("#chat-input").addEventListener("input", (e) => { $("#count").textContent = `${e.target.value.length}/800`; });
  $("#chat-input").addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("#chat-form").requestSubmit(); } });
  $("#ai-prov").addEventListener("change", (e) => {
    if (e.target.value) S.set("sel", e.target.value);
    local.chat = []; local.chatFor = null; syncScenario(); renderChat();
  });
  const off = S.on("sel", (n) => { if (alive && n && prov() !== n) { $("#ai-prov").value = n; local.chat = []; local.chatFor = null; syncScenario(); renderChat(); } });

  syncScenario();
  renderChat();
  renderHistory();
  if (local.res === null) {
    mount($("#out"), html`<div class="empty" style="margin-top:20px"><b>Belum ada analisis</b>Pilih provinsi, lalu tekan Buat analisis dan rekomendasi. Hasilnya berupa diagnosis, rencana aksi tiga pilar, SWOT, dan peringatan dini yang bisa diunduh sebagai PDF.</div>`);
  }
  return () => { alive = false; off(); local.ctl?.abort("cancel"); local.chatCtl?.abort("cancel"); clearInterval(local.timer); };
}
