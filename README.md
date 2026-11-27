# SATRIA-AI

Aplikasi web untuk memetakan tekanan persaingan kerja di 38 provinsi Indonesia (2021–2025), mencoba simulasi skenario indikator ketenagakerjaan, dan menyusun draf policy brief dengan bantuan Gemini AI.

## Fitur utama

- **Peta dan rapor provinsi:** Peta interaktif 38 provinsi Indonesia (mode warna tekanan ITPK, klaster, dan pulau), filter tahun 2021–2025, tampilan daftar untuk layar kecil, rapor provinsi, tabel peringkat, kuadran level-tren, korelasi, biplot PCA, dan ekspor CSV.
- **Simulator skenario:** Hitung ulang skor ITPK dari perubahan UMP, RLS, IPM, dan TPAK, lengkap dengan peringatan dini berbasis aturan, baseline TPT, serta perbandingan skenario A dan B.
- **Rekomendasi AI & chat:** Penyusunan draf policy brief (kerangka SATRIA 3K) dan tanya-jawab kontekstual via Gemini API dengan validasi angka terhadap data. Jika API key belum diisi atau layanan sedang bermasalah, sistem otomatis memakai aturan baku.
- **Provinsi sejenis & cari kerja:** Pencarian 3 provinsi terdekat berdasarkan profil indikator dan rekomendasi tujuan kerja menurut tingkat pendidikan.
- **Metodologi & data:** Ringkasan pemeriksaan kualitas data, glosarium istilah, dan keterbatasan model.

## Menjalankan di lokal

```bash
python -m venv .venv
# Windows (PowerShell): .\.venv\Scripts\Activate.ps1
# Linux / macOS:       source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --port 8000
```

Buka `http://127.0.0.1:8000`.

Jika ingin mengaktifkan fitur AI, isi `GEMINI_API_KEY` (dan sesuaikan `GEMINI_MODEL` bila perlu, misalnya `gemini-3.5-flash-lite`) di file `.env`, lalu nyalakan ulang server. Tanpa API key, seluruh fitur tetap bisa dipakai menggunakan rekomendasi aturan baku.

## Docker

```bash
cp .env.example .env
docker compose up --build
```

## Pengujian

```bash
pip install -r requirements-dev.txt
python -m pytest
```

## Struktur folder

```text
app/        Backend FastAPI, analitik, klien Gemini, dan generator PDF
frontend/   Antarmuka statis (HTML, CSS, ES modules, peta SVG 38 provinsi)
data/       Dataset panel BPS 2021–2025 dan hasil analisis
scripts/    Skrip bantu (build_report, fake_gemini_server, e2e)
tests/      Unit & API test (pytest)
```

## Catatan data

- Data panel BPS digunakan sesuai sumber yang tersedia; beberapa nilai Gini 2022 dan UMP ditandai pada halaman Metodologi untuk verifikasi lanjutan.
- Proyeksi TPT pada simulator merupakan baseline statistik dengan rentang galat, bukan jaminan dampak kebijakan.
- Rekomendasi yang dihasilkan bersifat draf pendukung keputusan dan tetap perlu ditinjau pejabat teknis terkait.
