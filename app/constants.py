"""Static domain knowledge for SATRIA-AI: labels, glossary, playbooks, thresholds."""

AMAN_MAX = 40.0
WASPADA_MAX = 65.0

# Early-warning thresholds are initial proposals; calibrate them against the data distribution.
EW_UMP_BIG_PCT = 10.0
EW_RLS_STEP = 0.5
EW_TPAK_MIN_GAIN = 1.0

INDICATORS = {
    "tpt": {"label": "Pengangguran terbuka", "short": "TPT", "unit": "%", "dec": 2,
            "desc": "Persentase angkatan kerja yang sedang mencari kerja dan belum bekerja."},
    "ipm": {"label": "Indeks pembangunan manusia", "short": "IPM", "unit": "", "dec": 1,
            "desc": "Ukuran gabungan kualitas hidup: kesehatan, pendidikan, dan standar hidup."},
    "rls": {"label": "Lama sekolah rata-rata", "short": "RLS", "unit": "tahun", "dec": 2,
            "desc": "Rata-rata jumlah tahun sekolah penduduk dewasa di suatu daerah."},
    "tpak": {"label": "Partisipasi angkatan kerja", "short": "TPAK", "unit": "%", "dec": 1,
             "desc": "Persentase penduduk usia kerja yang bekerja atau mencari kerja."},
    "ump": {"label": "Upah minimum provinsi", "short": "UMP", "unit": "juta rupiah", "dec": 2,
            "desc": "Upah minimum yang berlaku di provinsi tersebut, dalam juta rupiah per bulan."},
    "gini": {"label": "Ketimpangan pengeluaran", "short": "Gini", "unit": "", "dec": 1,
             "desc": "Ukuran ketimpangan antara 0 dan 100; semakin tinggi semakin timpang."},
}

GLOSSARY = {
    "ITPK": "Indeks Tekanan Persaingan Kerja, skor 0 sampai 100. Semakin tinggi, semakin ketat orang bersaing mendapatkan pekerjaan layak.",
    "Klaster": "Kelompok provinsi dengan masalah ketenagakerjaan yang mirip, dibentuk otomatis dari data.",
    "What-if": "Simulasi bagaimana jika: mengubah indikator untuk melihat perkiraan pergeseran skor.",
    "SATRIA 3K": "Tiga pilar kebijakan: Konektivitas, Kompetensi, dan Kapasitas.",
    "Median": "Nilai tengah dari 38 provinsi: separuh provinsi di atasnya, separuh di bawahnya.",
    "Baseline": "Tebakan pembanding paling sederhana: nilai tahun depan sama dengan tahun ini.",
}
for _k, _v in INDICATORS.items():
    GLOSSARY[_v["short"]] = _v["desc"]

# Tile-map layout: (abbreviation, column, row); positions approximate geography.
TILES = {
    "Aceh": ("ACE", 0, 0), "Sumatera Utara": ("SMU", 1, 0), "Sumatera Barat": ("SMB", 0, 1),
    "Riau": ("RIA", 1, 1), "Kepulauan Riau": ("KRI", 2, 1), "Jambi": ("JAM", 1, 2),
    "Sumatera Selatan": ("SMS", 2, 2), "Bangka Belitung": ("BBL", 3, 2), "Bengkulu": ("BKL", 1, 3),
    "Lampung": ("LPG", 2, 3), "Banten": ("BTN", 3, 3), "DKI Jakarta": ("JKT", 4, 3),
    "Jawa Barat": ("JBR", 5, 3), "Jawa Tengah": ("JTG", 6, 3), "DI. Yogyakarta": ("DIY", 6, 4),
    "Jawa Timur": ("JTM", 7, 3), "Bali": ("BAL", 8, 3), "Nusa Tenggara Barat": ("NTB", 9, 3),
    "Nusa Tenggara Timur": ("NTT", 10, 3), "Kalimantan Barat": ("KBR", 4, 1),
    "Kalimantan Tengah": ("KTG", 5, 1), "Kalimantan Selatan": ("KSL", 5, 2),
    "Kalimantan Timur": ("KTM", 6, 1), "Kalimantan Utara": ("KTR", 6, 0),
    "Sulawesi Utara": ("SLU", 9, 0), "Gorontalo": ("GOR", 8, 0), "Sulawesi Tengah": ("STG", 8, 1),
    "Sulawesi Barat": ("SLB", 7, 1), "Sulawesi Selatan": ("SLS", 7, 2),
    "Sulawesi Tenggara": ("SGR", 8, 2), "Maluku Utara": ("MLU", 10, 0), "Maluku": ("MAL", 11, 2),
    "Papua Barat Daya": ("PBD", 11, 0), "Papua Barat": ("PBR", 12, 0), "Papua": ("PAP", 13, 0),
    "Papua Tengah": ("PTG", 12, 1), "Papua Pegunungan": ("PPG", 13, 1), "Papua Selatan": ("PSL", 13, 2),
}

CLUSTERS = {
    1: {"kode": "K1", "nama": "Persaingan formal sangat ketat",
        "teknis": "Hyper-Competitive Formal Bottleneck",
        "deskripsi": "Banyak lulusan terdidik berebut kursi formal yang terbatas, dan UMP tinggi menarik pencari kerja dari daerah lain."},
    2: {"kode": "K2", "nama": "Sektor padat modal, warga lokal tertinggal",
        "teknis": "Extractive Enclave and Skill Mismatch",
        "deskripsi": "Upah kompetitif dan ketimpangan rendah, tetapi sektor ekstraktif padat modal sulit menyerap warga lokal."},
    3: {"kode": "K3", "nama": "Pengangguran rendah, upah rendah",
        "teknis": "Low-Wage Saturation and Informal Trap",
        "deskripsi": "TPT tampak rendah karena pekerja terserap di sektor informal atau pariwisata berupah rendah."},
    4: {"kode": "K4", "nama": "Hambatan pendidikan dasar",
        "teknis": "Pre-Industrial and Structural Barrier",
        "deskripsi": "TPAK sangat tinggi tetapi ekonomi masih subsisten dan pendidikan dasar masih rendah."},
}

AGENCIES = [
    "Bappeda", "Bappenas", "Disnaker", "Kemnaker", "Dewan Pengupahan", "Dinas Pendidikan", "Dinas PU",
    "Diskominfo", "Dinas Koperasi dan UKM", "Dinas Perindustrian", "Dinas Pariwisata", "Dinas Pertanian",
    "Dinas Sosial", "BLK", "Biro Ekonomi", "Biro Pemerintahan", "Kemendikbudristek", "Pemerintah Pusat",
    "Dinas Penanaman Modal", "Asosiasi industri",
]

WINDOWS = ("0-6 bulan", "6-18 bulan", "18-36 bulan")

PLAYBOOK = {
    1: [
        {"pilar": "Konektivitas", "aksi": "Satukan portal pasar kerja daerah dan perluas kawasan industri ke daerah penyangga.",
         "pelaksana": "Disnaker, Bappeda", "jangka_waktu": "6-18 bulan", "sumber_pendanaan": "APBD",
         "risiko": "Lowongan yang terdaftar di portal tidak bertambah jika dunia usaha tidak dilibatkan.",
         "indikator_pemantauan": "TPT dan TPAK", "dasar": ["tpt", "tpak"]},
        {"pilar": "Kompetensi", "aksi": "Selaraskan kurikulum SMK dan BLK dengan sektor unggulan daerah bersama industri, disertai sertifikasi kompetensi.",
         "pelaksana": "Dinas Pendidikan, Disnaker", "jangka_waktu": "6-18 bulan", "sumber_pendanaan": "APBD, kemitraan swasta",
         "risiko": "Lulusan tetap tidak terserap bila lowongan formal tidak tumbuh.",
         "indikator_pemantauan": "TPT dan RLS", "dasar": ["tpt", "rls"]},
        {"pilar": "Kapasitas", "aksi": "Beri insentif fiskal bagi investasi padat karya dan pantau tren UMP agar tidak mendorong migrasi berlebih.",
         "pelaksana": "Bappeda, Dewan Pengupahan", "jangka_waktu": "18-36 bulan", "sumber_pendanaan": "APBD, insentif daerah",
         "risiko": "Insentif tidak menghasilkan lapangan kerja baru tanpa syarat penyerapan tenaga kerja.",
         "indikator_pemantauan": "UMP dan TPT", "dasar": ["ump", "tpt"]},
    ],
    2: [
        {"pilar": "Konektivitas", "aksi": "Hubungkan pasar kerja lokal dengan perusahaan sektor ekstraktif dan bangun akses ke sentra agro.",
         "pelaksana": "Disnaker, Dinas PU", "jangka_waktu": "6-18 bulan", "sumber_pendanaan": "APBD, Dana Bagi Hasil",
         "risiko": "Perusahaan merekrut dari luar daerah bila warga lokal belum bersertifikat.",
         "indikator_pemantauan": "TPT dan TPAK", "dasar": ["tpt", "tpak"]},
        {"pilar": "Kompetensi", "aksi": "Selenggarakan pelatihan dan sertifikasi hilirisasi tambang atau agro bagi warga lokal.",
         "pelaksana": "Disnaker, BLK", "jangka_waktu": "6-18 bulan", "sumber_pendanaan": "Dana Bagi Hasil, tanggung jawab sosial perusahaan",
         "risiko": "Pelatihan tidak berujung penempatan kerja tanpa komitmen perusahaan.",
         "indikator_pemantauan": "RLS dan IPM", "dasar": ["rls", "ipm"]},
        {"pilar": "Kapasitas", "aksi": "Manfaatkan Dana Bagi Hasil dan program tanggung jawab sosial perusahaan untuk pelatihan, dengan syarat penyerapan tenaga kerja lokal.",
         "pelaksana": "Bappeda, Biro Ekonomi", "jangka_waktu": "18-36 bulan", "sumber_pendanaan": "Dana Bagi Hasil",
         "risiko": "Syarat tenaga kerja lokal sulit ditegakkan tanpa pengawasan.",
         "indikator_pemantauan": "UMP dan Gini", "dasar": ["ump", "gini"]},
    ],
    3: [
        {"pilar": "Konektivitas", "aksi": "Bangun platform digital bagi UMKM dan pariwisata serta akses pasar kerja ke daerah tujuan.",
         "pelaksana": "Diskominfo, Dinas Koperasi dan UKM", "jangka_waktu": "6-18 bulan", "sumber_pendanaan": "APBD",
         "risiko": "Pelaku usaha kecil tidak memakai platform tanpa pendampingan.",
         "indikator_pemantauan": "TPAK dan UMP", "dasar": ["tpak", "ump"]},
        {"pilar": "Kompetensi", "aksi": "Digitalisasi UMKM dan pelatihan keterampilan bernilai tambah.",
         "pelaksana": "Disnaker, Dinas Koperasi dan UKM", "jangka_waktu": "6-18 bulan", "sumber_pendanaan": "APBD, kemitraan swasta",
         "risiko": "Keterampilan baru tidak menaikkan pendapatan jika pasar tidak tumbuh.",
         "indikator_pemantauan": "RLS dan IPM", "dasar": ["rls", "ipm"]},
        {"pilar": "Kapasitas", "aksi": "Dorong formalisasi usaha kecil dan insentif kenaikan upah berbasis produktivitas.",
         "pelaksana": "Bappeda, Dewan Pengupahan", "jangka_waktu": "18-36 bulan", "sumber_pendanaan": "APBD",
         "risiko": "Formalisasi menambah beban biaya usaha kecil jika tidak disertai insentif.",
         "indikator_pemantauan": "UMP dan Gini", "dasar": ["ump", "gini"]},
    ],
    4: [
        {"pilar": "Konektivitas", "aksi": "Bangun infrastruktur dasar dan digital perintis serta akses transportasi ke pusat layanan.",
         "pelaksana": "Dinas PU, Diskominfo", "jangka_waktu": "18-36 bulan", "sumber_pendanaan": "Dana Otonomi Khusus, Pemerintah Pusat",
         "risiko": "Biaya logistik wilayah pegunungan dan kepulauan membuat target waktu mudah meleset.",
         "indikator_pemantauan": "TPAK", "dasar": ["tpak"]},
        {"pilar": "Kompetensi", "aksi": "Perkuat pendidikan dasar, literasi, dan pelatihan keterampilan dasar yang sesuai konteks lokal.",
         "pelaksana": "Dinas Pendidikan", "jangka_waktu": "18-36 bulan", "sumber_pendanaan": "Dana Otonomi Khusus",
         "risiko": "Ketersediaan guru dan akses sekolah menjadi hambatan utama.",
         "indikator_pemantauan": "RLS dan IPM", "dasar": ["rls", "ipm"]},
        {"pilar": "Kapasitas", "aksi": "Optimalkan Dana Otonomi Khusus, petakan hambatan birokrasi, dan minta pendampingan pemerintah pusat.",
         "pelaksana": "Bappeda, Biro Pemerintahan", "jangka_waktu": "18-36 bulan", "sumber_pendanaan": "Dana Otonomi Khusus",
         "risiko": "Kapasitas perencanaan daerah baru masih berkembang setelah pemekaran.",
         "indikator_pemantauan": "UMP dan TPT", "dasar": ["ump", "tpt"]},
    ],
}

EDUCATION = {"sma": "SMA atau SMK", "dip": "Diploma", "s1": "S1 atau lebih"}

SUGGESTED_QUESTIONS = [
    "Mengapa skor provinsi ini tinggi atau rendah?",
    "Indikator mana yang paling perlu diperbaiki lebih dulu?",
    "Apa risiko menaikkan UMP pada skenario ini?",
    "Provinsi mana yang bisa dijadikan contoh dan mengapa?",
]
