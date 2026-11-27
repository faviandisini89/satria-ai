import { api } from "../api.js";
import * as S from "../state.js";
import { html, raw, mount, nf, signed } from "../format.js";
import { skeleton, errorState } from "../ui.js";

const pf = (p) => (p < 0.001 ? "< 0,001" : nf(p, 3));

export async function render(root) {
  const meta = S.get("meta");
  let alive = true;
  root.innerHTML = html`<header class="page-head"><div class="eyebrow">Metodologi dan data</div><h1>Bagaimana angka ini dibuat dan seberapa bisa dipercaya?</h1>
    <p>Rumus, pemeriksaan kualitas data, hasil uji ketahanan, dan keterbatasan dijelaskan terbuka. Semua angka dihitung dari data BPS 2021 sampai 2025 yang dikompilasi tim.</p></header><div id="out">${skeleton(8)}</div>`.s;
  const $ = (s) => root.querySelector(s);

  async function load() {
    try {
      const d = await api.get("/api/methodology");
      if (!alive) return;
      const L = d.laporan;
      const m = L?.models_cleaned;
      mount($("#out"), html`
        <section class="card"><div class="card-head"><div><h2>Cara menghitung skor ITPK</h2><p>Indeks Tekanan Persaingan Kerja, skala 0 sampai 100</p></div></div>
          <div class="table-wrap"><table><thead><tr><th>Indikator</th><th class="n">Bobot</th></tr></thead><tbody>${Object.entries(meta.bobot).map(([k, v]) => html`<tr><td>${k}</td><td class="n">${nf(v, 2)}</td></tr>`)}</tbody></table></div>
          <p class="small" style="margin-top:12px">Setiap indikator distandarisasi (z-score) memakai 178 baris provinsi-tahun yang bukan salinan provinsi induk, dibobot, lalu diskalakan ke 0 sampai 100. Status: Aman di bawah ${meta.ambang.aman_max}, Waspada ${meta.ambang.aman_max} sampai ${meta.ambang.waspada_max - 1}, Siaga ${meta.ambang.waspada_max} ke atas. Bobot dan ambang adalah keputusan tim.</p>
          ${L ? html`<p class="small">Uji ketahanan: bila bobot diacak plus minus 20% sebanyak 1.000 kali, korelasi peringkat rata-rata ${nf(L.itpk_sensitivity.rho_mean, 3)} (minimum ${nf(L.itpk_sensitivity.rho_min, 3)}) dan lima provinsi teratas tidak berubah. Dengan bobot sama rata korelasinya ${nf(L.itpk_sensitivity.equal_weights_rho, 3)}.</p>` : ""}</section>
        <section class="card"><div class="card-head"><div><h2>Pemeriksaan kualitas data</h2><p>Dijalankan otomatis setiap server dinyalakan</p></div></div>
          <div class="table-wrap"><table><thead><tr><th>Pemeriksaan</th><th>Jenis</th><th>Hasil</th></tr></thead><tbody>${d.gerbang.map((g) => html`<tr><td>${g.gate}</td><td>${g.level === "hard" ? "Wajib lolos" : "Peringatan"}</td><td>${g.pass ? html`<span class="badge aman">Lolos</span>` : html`<span class="badge waspada">Perlu ditinjau</span>`}</td></tr>`)}</tbody></table></div>
          <div class="kpis" style="margin-top:16px"><div class="kpi"><div class="k">Baris data</div><div class="v">${d.himpunan.A}</div></div><div class="kpi"><div class="k">Baris analisis utama</div><div class="v">${d.himpunan.B}</div></div>
            <div class="kpi"><div class="k">Baris salinan provinsi induk</div><div class="v">${d.flag.salinan_induk}</div></div><div class="kpi"><div class="k">Provinsi Gini 2022 menyimpang</div><div class="v">${d.flag.gini_2022_ragu.length}</div></div>
            <div class="kpi"><div class="k">Baris UMP meragukan</div><div class="v">${d.flag.ump_ragu.length}</div></div></div>
          <div class="callout warn small" style="margin-top:14px"><b>Apa artinya</b>Provinsi pemekaran Papua memakai nilai provinsi induk pada 2021 sampai 2023, jadi baris itu tidak ikut analisis utama dan tren lima tahun mereka tidak ditampilkan. Gini 2022 di delapan provinsi menyimpang dari pola tahun lain, dan lima nilai UMP perlu diverifikasi ke sumber resmi. Seluruh baris ditandai, tidak ada yang dihapus.</div></section>
        ${L ? html`<section class="card"><div class="card-head"><div><h2>Hasil uji statistik</h2><p>Ringkasan, dihitung ulang oleh pipeline tim</p></div></div>
          <div class="stack">
            <div><h3 style="font-size:1rem;margin-bottom:6px">Klaster K-Means (k=4, 6 indikator, 2025)</h3>
              <p class="small">Kualitas pemisahan (silhouette) tertinggi pada k=2 (${nf(L.kmeans_6var.silhouette["2"], 3)}); k=4 bernilai ${nf(L.kmeans_6var.silhouette["4"], 3)} dan dipilih karena makna kebijakan. Stabilitas bootstrap k=4 (ARI) ${nf(L.kmeans_6var.stability_ari["4"], 2)}: sedang. Pengelompokan 6 pulau kurang cocok dengan kemiripan indikator (silhouette ${nf(L.island_vs_kmeans.silhouette_island_partition_6var, 3)}).</p></div>
            <div><h3 style="font-size:1rem;margin-bottom:6px">Gini antar pulau (Kruskal-Wallis, rata-rata provinsi)</h3>
              <p class="small">H = ${nf(L.kw_gini_island.province_mean_B_38.H, 2)}; p = ${pf(L.kw_gini_island.province_mean_B_38.p)}; ukuran efek epsilon-kuadrat ${nf(L.kw_gini_island.province_mean_B_38.epsilon2, 2)}. Pengujian memakai rata-rata provinsi (n = 38) agar pengamatan berulang tidak menggelembungkan hasil.</p></div>
            <div><h3 style="font-size:1rem;margin-bottom:6px">Model prediksi TPT dibanding tebakan sederhana</h3>
              <div class="table-wrap"><table><thead><tr><th>Uji</th><th>Model</th><th class="n">R2</th><th class="n">MAE (poin)</th></tr></thead><tbody>
                <tr><td>Uji 2025</td><td>Baseline (TPT tahun lalu)</td><td class="n">${nf(m.naive_2025.r2, 3)}</td><td class="n">${nf(m.naive_2025.mae, 3)}</td></tr>
                <tr><td>Uji 2025</td><td>Random Forest</td><td class="n">${nf(m.rf_2025.r2, 3)}</td><td class="n">${nf(m.rf_2025.mae, 3)}</td></tr>
                <tr><td>Uji 2025</td><td>Ridge</td><td class="n">${nf(m.ridge_2025.r2, 3)}</td><td class="n">${nf(m.ridge_2025.mae, 3)}</td></tr>
                <tr><td>Leave-one-province-out</td><td>Baseline</td><td class="n">${nf(m.lopo_naive.r2, 3)}</td><td class="n">${nf(m.lopo_naive.mae, 3)}</td></tr>
                <tr><td>Leave-one-province-out</td><td>Random Forest</td><td class="n">${nf(m.lopo_rf.r2, 3)}</td><td class="n">${nf(m.lopo_rf.mae, 3)}</td></tr></tbody></table></div>
              <p class="small" style="margin-top:8px">Hasilnya campuran: baseline menang pada uji 2025, Random Forest sedikit unggul pada validasi lain. Karena itu aplikasi tidak menyajikan proyeksi TPT sebagai dampak kebijakan, hanya baseline dengan rentang galat.</p></div>
            <div class="detail-only"><h3 style="font-size:1rem;margin-bottom:6px">Asosiasi perubahan TPT dengan perubahan indikator (n = ${d.asosiasi.n})</h3>
              <div class="table-wrap"><table><thead><tr><th>Indikator</th><th class="n">Koefisien</th><th class="n">p</th></tr></thead><tbody>${[["ump_pct", "UMP naik 1%"], ["rls", "Lama sekolah +1 tahun"], ["ipm", "IPM +1 poin"], ["tpak", "TPAK +1 poin"]].map(([k, l]) => html`<tr><td>${l}</td><td class="n">${signed(d.asosiasi[k].beta, 3)}</td><td class="n">${pf(d.asosiasi[k].p)}</td></tr>`)}</tbody></table></div>
              <p class="tiny muted" style="margin-top:6px">R2 ${nf(d.asosiasi.r2, 3)}. Hanya UMP yang signifikan pada 5%, arahnya kecil dan rapuh. Bukan bukti sebab-akibat.</p></div>
          </div></section>` : html`<section class="card"><div class="callout warn"><b>Laporan uji belum tersedia</b>Jalankan python scripts/build_report.py untuk membuatnya.</div></section>`}
        <section class="card"><h2 style="font-size:1.2rem;margin-bottom:10px">Keterbatasan yang perlu diketahui</h2><ul class="small" style="margin:0;padding-left:1.2em;display:grid;gap:6px">
          <li>Skor ITPK adalah indeks gabungan dengan bobot pilihan tim, bukan ukuran resmi.</li>
          <li>Simulator hanya menghitung ulang skor; proyeksi TPT bukan dampak skenario dan hubungan UMP dengan TPT hanya asosiasi lemah.</li>
          <li>Klaster stabilitasnya sedang dan klaster K4 hanya berisi dua provinsi.</li>
          <li>Data tidak memuat jumlah lowongan, sektor lapangan usaha, maupun biaya hidup, sehingga rekomendasi mobilitas hanya gambaran makro.</li>
          <li>Rekomendasi kebijakan adalah draf berbasis aturan per klaster dan pemeriksaan AI; bukan evaluasi program nyata dan perlu dikaji bersama instansi terkait.</li>
          <li>Nilai asli BPS belum diverifikasi ulang oleh pengembang untuk Gini 2022 dan lima nilai UMP yang ditandai.</li></ul></section>
        <section class="card"><h2 style="font-size:1.2rem;margin-bottom:10px">Istilah</h2><dl style="display:grid;grid-template-columns:minmax(90px,max-content) 1fr;gap:8px 16px;margin:0">${Object.entries(meta.glosarium).map(([k, v]) => html`<dt style="font-weight:700">${k}</dt><dd style="margin:0" class="small">${v}</dd>`)}</dl></section>
        <section class="card"><div class="row" style="justify-content:space-between;align-items:center"><div><h2 style="font-size:1.1rem">Data bersih</h2><p class="small muted" style="margin:4px 0 0">Seluruh 190 baris dengan kolom penanda kualitas.</p></div><a class="btn" href="/api/export/panel.csv" download><svg aria-hidden="true"><use href="#i-download"/></svg>Unduh CSV</a></div></section>`);
    } catch (e) {
      if (!alive) return;
      mount($("#out"), errorState("Halaman gagal dimuat", e.message));
      $("#out [data-retry]").addEventListener("click", load);
    }
  }
  await load();
  return () => { alive = false; };
}
