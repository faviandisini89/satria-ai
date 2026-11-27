"""Analytics core: builds the data bundle once and answers every query from it."""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.preprocessing import StandardScaler

from . import constants as C
from .pipeline import DOB, ISLAND_OF, W0, add_flags, load_raw, quality_gates, validate

COLS6 = ["TPT", "RLS", "IPM", "LN_UMP", "TPAK", "GINI"]
KEYMAP = {"tpt": "TPT", "ipm": "IPM", "rls": "RLS", "tpak": "TPAK", "gini": "GINI"}
TREND_BREAK = set(DOB) | {"Papua", "Papua Barat"}
SEED = 42


class NotFound(ValueError):
    pass


@dataclass
class ItpkParams:
    mu: dict
    sd: dict
    lo: float
    hi: float


@dataclass
class Bundle:
    df: pd.DataFrame
    params: ItpkParams
    cluster_of: dict
    cluster_means: dict
    medians: dict
    assoc: dict
    tpt_band: float
    gini_high: float
    years: list
    gates: list
    flags: dict
    validation: dict
    pca: dict
    corr: list
    names: list = field(default_factory=list)


def status_of(score: float) -> str:
    if score < C.AMAN_MAX:
        return "Aman"
    if score < C.WASPADA_MAX:
        return "Waspada"
    return "Siaga"


def _raw(params: ItpkParams, v) -> float:
    z = {k: (v[k] - params.mu[k]) / params.sd[k] for k in COLS6}
    return (W0["TPT"] * z["TPT"] + W0["RLS"] * z["RLS"] + W0["IPM"] * z["IPM"] + W0["LN_UMP"] * z["LN_UMP"]
            - W0["nTPAK"] * z["TPAK"] + W0["GINI"] * z["GINI"])


def score_values(params: ItpkParams, v: dict) -> float:
    return (_raw(params, v) - params.lo) / (params.hi - params.lo) * 100.0


def _fit_params(main: pd.DataFrame) -> ItpkParams:
    mu = {c: float(main[c].mean()) for c in COLS6}
    sd = {c: float(main[c].std(ddof=0)) for c in COLS6}
    tmp = ItpkParams(mu, sd, 0.0, 1.0)
    raws = main.apply(lambda r: _raw(tmp, r), axis=1)
    return ItpkParams(mu, sd, float(raws.min()), float(raws.max()))


def _clean_pairs(df: pd.DataFrame) -> pd.DataFrame:
    d = df.sort_values(["PROVINSI", "TAHUN"]).copy()
    for c in ["TPT", "RLS", "IPM", "LN_UMP", "TPAK", "GINI"]:
        d["l_" + c] = d.groupby("PROVINSI")[c].shift(1)
    d["l_flag"] = d.groupby("PROVINSI").salinan_induk.shift(1)
    brk = d.PROVINSI.isin(list(TREND_BREAK)) & (d.TAHUN == 2024)
    m = d.dropna(subset=["l_TPT"])
    return m[(m.salinan_induk == 0) & (m.l_flag == 0) & ~brk.loc[m.index]].reset_index(drop=True)


def _delta_regression(df: pd.DataFrame) -> tuple[dict, float]:
    m = _clean_pairs(df)
    y = (m.TPT - m.l_TPT).values
    X = np.c_[np.ones(len(m)), (m.LN_UMP - m.l_LN_UMP).values * 100, (m.RLS - m.l_RLS).values,
              (m.IPM - m.l_IPM).values, (m.TPAK - m.l_TPAK).values]
    beta = np.linalg.lstsq(X, y, rcond=None)[0]
    res = y - X @ beta
    n, k = X.shape
    xtx = np.linalg.inv(X.T @ X)
    meat = (X * res[:, None]).T @ (X * res[:, None])
    se = np.sqrt(np.diag(xtx @ meat @ xtx * n / (n - k)))
    p = 2 * (1 - stats.t.cdf(np.abs(beta / se), n - k))
    names = ["const", "ump_pct", "rls", "ipm", "tpak"]
    assoc = {nm: {"beta": float(b), "p": float(pp), "ci": [float(b - 1.98 * s), float(b + 1.98 * s)]}
             for nm, b, s, pp in zip(names, beta, se, p)}
    assoc["n"] = int(n)
    assoc["r2"] = float(1 - res.var() / y.var())
    band = float(np.abs(m.TPT - m.l_TPT).mean())
    return assoc, band


def build_bundle(path: Path) -> Bundle:
    df = load_raw(str(path))
    validation = validate(df)
    df, gini_spike = add_flags(df)
    gates = quality_gates(df)
    main = df[df.salinan_induk == 0]
    params = _fit_params(main)
    df["ITPK"] = df.apply(lambda r: score_values(params, r), axis=1)
    c25 = df[df.TAHUN == 2025].set_index("PROVINSI")

    z = StandardScaler().fit_transform(c25[COLS6])
    labels = KMeans(4, n_init=100, random_state=SEED).fit(z).labels_
    tmp = c25.assign(raw_k=labels)
    order = tmp.groupby("raw_k").ITPK.mean().sort_values(ascending=False).index.tolist()
    rank_of = {raw: i + 1 for i, raw in enumerate(order)}
    cluster_of = {p: rank_of[int(k)] for p, k in zip(c25.index, labels)}
    cluster_means = {}
    for k in range(1, 5):
        members = [p for p, kk in cluster_of.items() if kk == k]
        sub = c25.loc[members]
        cluster_means[k] = {"n": len(members), "anggota": sorted(members),
                            "rata": {"tpt": sub.TPT.mean(), "ipm": sub.IPM.mean(), "rls": sub.RLS.mean(),
                                     "tpak": sub.TPAK.mean(), "ump": sub.UMP.mean() / 1e6,
                                     "gini": sub.GINI.mean(), "itpk": sub.ITPK.mean()}}

    medians = {"tpt": float(c25.TPT.median()), "ipm": float(c25.IPM.median()), "rls": float(c25.RLS.median()),
               "tpak": float(c25.TPAK.median()), "ump": float(c25.UMP.median() / 1e6),
               "gini": float(c25.GINI.median()), "tpt_p75": float(c25.TPT.quantile(0.75))}
    assoc, band = _delta_regression(df)

    zp = StandardScaler().fit_transform(c25[COLS6])
    pca = PCA(2).fit(zp)
    coords = pca.transform(zp)
    comps = pca.components_.copy()
    if comps[0][COLS6.index("TPT")] < 0:
        coords[:, 0] *= -1
        comps[0] *= -1
    if comps[1][COLS6.index("LN_UMP")] < 0:
        coords[:, 1] *= -1
        comps[1] *= -1
    pca_info = {"varians": [float(x) for x in pca.explained_variance_ratio_],
                "titik": [{"nama": p, "pc1": float(a), "pc2": float(b), "klaster": cluster_of[p]}
                          for p, (a, b) in zip(c25.index, coords)],
                "beban": {k: [float(comps[0][i]), float(comps[1][i])]
                          for i, k in enumerate(["tpt", "rls", "ipm", "ump", "tpak", "gini"])}}
    corr = [{"indikator": k, "r": float(c25.TPT.corr(c25[col]))}
            for k, col in [("tpak", "TPAK"), ("rls", "RLS"), ("ipm", "IPM"), ("ump", "UMP"), ("gini", "GINI")]]
    corr.sort(key=lambda x: abs(x["r"]), reverse=True)

    flags = {"salinan_induk": int(df.salinan_induk.sum()), "gini_2022_ragu": gini_spike,
             "ump_ragu": df[df.ump_ragu == 1][["TAHUN", "PROVINSI"]].values.tolist(),
             "wilayah_lama": int(df.wilayah_lama.sum())}
    return Bundle(df=df, params=params, cluster_of=cluster_of, cluster_means=cluster_means, medians=medians,
                  assoc=assoc, tpt_band=band, gini_high=float(round(c25.GINI.quantile(0.75))),
                  years=sorted(int(y) for y in df.TAHUN.unique()), gates=gates, flags=flags,
                  validation=validation, pca=pca_info, corr=corr, names=sorted(c25.index.tolist()))


# ----------------------------------------------------------------------------- records
def _row(b: Bundle, name: str, year: int = 2025) -> pd.Series:
    r = b.df[(b.df.PROVINSI == name) & (b.df.TAHUN == year)]
    if r.empty:
        raise NotFound(f"Provinsi atau tahun tidak ditemukan: {name} {year}")
    return r.iloc[0]


def _rank(b: Bundle, name: str, year: int, score: float | None = None) -> int:
    d = b.df[b.df.TAHUN == year]
    s = d[d.PROVINSI == name].ITPK.iloc[0] if score is None else score
    return int(1 + (d[d.PROVINSI != name].ITPK > s).sum())


def _record(b: Bundle, r: pd.Series) -> dict:
    abbr, col, row = C.TILES[r.PROVINSI]
    return {"nama": r.PROVINSI, "singkatan": abbr, "kolom": col, "baris": row, "pulau": r.pulau,
            "tahun": int(r.TAHUN), "tpt": float(r.TPT), "ipm": float(r.IPM), "rls": float(r.RLS),
            "tpak": float(r.TPAK), "ump": float(r.UMP / 1e6), "gini": float(r.GINI),
            "itpk": float(r.ITPK), "status": status_of(r.ITPK), "peringkat": _rank(b, r.PROVINSI, int(r.TAHUN)),
            "klaster": b.cluster_of[r.PROVINSI]}


def provinces(b: Bundle, year: int = 2025) -> list[dict]:
    if year not in b.years:
        raise NotFound(f"Tahun tidak tersedia: {year}")
    d = b.df[b.df.TAHUN == year].copy()
    d["rk"] = d.ITPK.rank(ascending=False, method="min").astype(int)
    out = []
    for _, r in d.iterrows():
        rec = _record(b, r)
        rec["peringkat"] = int(r.rk)
        out.append(rec)
    return sorted(out, key=lambda x: x["nama"])


def data_notes(name: str, flags: dict) -> list[str]:
    n = []
    if name in DOB:
        n.append("Data 2021 sampai 2023 menyalin provinsi induk, jadi tren lima tahun tidak sebanding.")
    if name in ("Papua", "Papua Barat"):
        n.append("Cakupan wilayah berubah pada 2024, jadi tren lima tahun tidak sebanding.")
    if name in flags["gini_2022_ragu"]:
        n.append("Gini 2022 menyimpang dari pola tahun lain (skor 2025 tidak terpengaruh).")
    if name in ("Aceh", "Sumatera Utara", "Sumatera Barat"):
        n.append("UMP 2021 tiga provinsi ini identik dan perlu diverifikasi (skor 2025 tidak terpengaruh).")
    if name in ("Papua Pegunungan", "Papua Barat Daya"):
        n.append("UMP 2024 tampak tertukar dengan provinsi induk lain; skor 2025 memakai UMP 2025.")
    return n


def problem_type(b: Bundle, rec: dict) -> dict:
    m = b.medians
    if rec["klaster"] == 4:
        return {"tipe": "Hambatan struktural",
                "penjelasan": "Pendidikan dasar rendah dan ekonomi subsisten membuat angka pengangguran tidak mencerminkan peluang kerja."}
    if rec["tpt"] > m["tpt"] and rec["rls"] > m["rls"]:
        return {"tipe": "Pengangguran terdidik",
                "penjelasan": f"TPT ({_f(rec['tpt'], 2)}%) dan lama sekolah ({_f(rec['rls'], 2)} tahun) sama-sama di atas median nasional "
                              f"({_f(m['tpt'], 2)}% dan {_f(m['rls'], 2)} tahun): lulusan terdidik lebih banyak daripada lowongan formal."}
    if rec["tpt"] < m["tpt"] and rec["ump"] < m["ump"] and rec["tpak"] > m["tpak"]:
        return {"tipe": "Jebakan upah rendah atau informal",
                "penjelasan": f"TPT rendah ({_f(rec['tpt'], 2)}%) berdampingan dengan UMP di bawah median ({_f(rec['ump'], 2)} vs {_f(m['ump'], 2)} juta rupiah) "
                              f"dan TPAK tinggi: pekerjaan ada, tetapi berupah rendah."}
    return {"tipe": "Tekanan campuran",
            "penjelasan": "Indikator tidak mengikuti satu pola tunggal; tinjau tiap indikator terhadap median nasional."}


def _f(x: float, d: int = 1) -> str:
    return f"{x:.{d}f}".replace(".", ",")


def _trend_change(b: Bundle, name: str) -> float | None:
    if name in TREND_BREAK:
        return None
    s = b.df[b.df.PROVINSI == name].set_index("TAHUN").TPT
    return float(s[2025] - s[2021])


def detail(b: Bundle, name: str, year: int = 2025) -> dict:
    r = _row(b, name, year)
    rec = _record(b, r)
    s = b.df[b.df.PROVINSI == name].sort_values("TAHUN")
    ind = {}
    for k in C.INDICATORS:
        med = b.medians[k]
        v = rec[k]
        ind[k] = {"nilai": v, "median": med, "selisih": v - med,
                  "arah": "di atas" if v > med else ("di bawah" if v < med else "sama")}
    return {**rec, "klaster_info": {**C.CLUSTERS[rec["klaster"]]}, "tipe_masalah": problem_type(b, rec),
            "indikator": ind, "catatan_data": data_notes(name, b.flags),
            "tren": {"tahun": [int(x) for x in s.TAHUN], "tpt": [float(x) for x in s.TPT],
                     "itpk": [float(x) for x in s.ITPK]},
            "perubahan_tpt_2021_2025": _trend_change(b, name)}


def quadrant(b: Bundle) -> list[dict]:
    out = []
    for rec in provinces(b, 2025):
        ch = _trend_change(b, rec["nama"])
        if ch is None:
            out.append({"nama": rec["nama"], "singkatan": rec["singkatan"], "itpk": rec["itpk"], "perubahan_tpt": None,
                        "kuadran": None})
            continue
        high = rec["itpk"] >= C.AMAN_MAX
        better = ch < 0
        q = ("Tekanan tinggi, membaik" if high and better else "Tekanan tinggi, memburuk" if high
             else "Tekanan rendah, membaik" if better else "Tekanan rendah, memburuk")
        out.append({"nama": rec["nama"], "singkatan": rec["singkatan"], "itpk": rec["itpk"], "perubahan_tpt": ch,
                    "kuadran": q})
    return out


def ranking_changes(b: Bundle) -> dict:
    valid = [(p, _trend_change(b, p)) for p in b.names if _trend_change(b, p) is not None]
    valid.sort(key=lambda x: x[1])
    return {"membaik": [{"nama": p, "perubahan": c} for p, c in valid[:5]],
            "memburuk_2025": _worsening_2025(b)}


def _worsening_2025(b: Bundle) -> list[dict]:
    d = b.df.pivot(index="PROVINSI", columns="TAHUN", values="TPT")
    ch = (d[2025] - d[2024]).sort_values(ascending=False).head(4)
    return [{"nama": p, "perubahan": float(c), "catatan": "tafsirkan hati-hati" if p in TREND_BREAK else ""}
            for p, c in ch.items()]


# ----------------------------------------------------------------------------- simulation
def early_warnings(b: Bundle, rec: dict, s: dict, after: float) -> list[dict]:
    w = []
    if s["ump_pct"] > C.EW_UMP_BIG_PCT and rec["tpt"] > b.medians["tpt"]:
        w.append({"level": "Siaga", "pemicu": "UMP naik besar pada TPT di atas median",
                  "pesan": "Kenaikan UMP di atas 10% pada provinsi dengan TPT di atas median nasional berisiko menekan penyerapan tenaga kerja formal. Pertimbangkan kenaikan bertahap dan pelatihan."})
    if s["rls"] >= C.EW_RLS_STEP and s["tpak"] < C.EW_TPAK_MIN_GAIN:
        w.append({"level": "Waspada", "pemicu": "Pendidikan naik tanpa penambahan partisipasi kerja",
                  "pesan": "Pendidikan naik tanpa penambahan partisipasi atau lowongan formal dapat menambah pengangguran terdidik. Padukan dengan program penempatan kerja."})
    if after >= C.WASPADA_MAX and after >= rec["itpk"]:
        w.append({"level": "Siaga", "pemicu": "Skor tetap Siaga dan tidak membaik",
                  "pesan": "Skor tetap di tingkat Siaga dan tidak membaik pada skenario ini. Tinjau ulang skenario."})
    if s["ump_pct"] > 0 and s["rls"] == 0 and s["ipm"] == 0 and rec["gini"] >= b.gini_high:
        w.append({"level": "Waspada", "pemicu": "UMP naik tanpa peningkatan kualifikasi pada Gini tinggi",
                  "pesan": f"Gini sudah tinggi ({_f(rec['gini'])}); upah naik tanpa peningkatan kualifikasi dapat mempertahankan ketimpangan."})
    return w


def simulate(b: Bundle, name: str, ump_pct: float, rls: float, ipm: float, tpak: float) -> dict:
    r = _row(b, name, 2025)
    rec = _record(b, r)
    vals = {"TPT": r.TPT, "RLS": r.RLS + rls, "IPM": r.IPM + ipm, "TPAK": r.TPAK + tpak, "GINI": r.GINI,
            "LN_UMP": r.LN_UMP + math.log(1 + ump_pct / 100.0)}
    after = score_values(b.params, vals)
    s = {"ump_pct": ump_pct, "rls": rls, "ipm": ipm, "tpak": tpak}
    a = b.assoc["ump_pct"]
    assoc_ump = None
    if ump_pct > 0:
        assoc_ump = {"efek_poin": a["beta"] * ump_pct, "ci": [a["ci"][0] * ump_pct, a["ci"][1] * ump_pct],
                     "p": a["p"], "catatan": "Asosiasi historis yang lemah, bukan hubungan sebab-akibat."}
    return {"provinsi": name, "skenario": s,
            "sebelum": {"itpk": rec["itpk"], "status": rec["status"], "peringkat": rec["peringkat"]},
            "sesudah": {"itpk": after, "status": status_of(after), "peringkat": _rank(b, name, 2025, after)},
            "selisih": after - rec["itpk"],
            "tpt": {"nilai_2025": rec["tpt"], "baseline_2026": rec["tpt"], "rentang": b.tpt_band,
                    "catatan": "Perkiraan 2026 memakai nilai 2025 dengan rentang galat historis; bukan dampak skenario."},
            "asosiasi_ump": assoc_ump,
            "asosiasi_lain": {k: {"p": b.assoc[k]["p"], "signifikan": b.assoc[k]["p"] < 0.05} for k in ("rls", "ipm", "tpak")},
            "peringatan": early_warnings(b, rec, s, after)}


# ----------------------------------------------------------------------------- peers and mobility
def peers(b: Bundle, name: str, n: int = 3) -> dict:
    d = b.df[b.df.TAHUN == 2025].set_index("PROVINSI")
    if name not in d.index:
        raise NotFound(f"Provinsi tidak ditemukan: {name}")
    z = (d[COLS6] - d[COLS6].mean()) / d[COLS6].std(ddof=0)
    dist = np.sqrt(((z - z.loc[name]) ** 2).sum(axis=1)).drop(name).sort_values()
    out = []
    for p, dv in dist.head(n).items():
        rec = _record(b, _series(d, p))
        out.append({**rec, "jarak": float(dv), "kemiripan": float(100 / (1 + dv)), "perubahan_tpt": _trend_change(b, p)})
    me = _record(b, _series(d, name))
    return {"asal": {**me, "perubahan_tpt": _trend_change(b, name)}, "sejenis": out,
            "cerita_sukses": ranking_changes(b)["membaik"]}


def _series(d: pd.DataFrame, name: str) -> pd.Series:
    s = d.loc[name].copy()
    s["PROVINSI"] = name
    return s


def mobility(b: Bundle, origin: str, education: str) -> dict:
    if education not in C.EDUCATION:
        raise NotFound("Jenjang pendidikan tidak dikenal")
    recs = {r["nama"]: r for r in provinces(b, 2025)}
    if origin not in recs:
        raise NotFound(f"Provinsi tidak ditemukan: {origin}")
    me = recs[origin]
    m = b.medians

    def educated(q): return q["tpt"] > m["tpt"] and q["rls"] > m["rls"]
    def ok(q): return q["nama"] != origin and q["klaster"] != 4 and q["itpk"] < me["itpk"] and not (education != "sma" and educated(q))
    pool = [q for q in recs.values() if ok(q)]
    cand = [q for q in pool if q["ump"] >= me["ump"]]
    relaxed = False
    if len(cand) < 3:
        cand, relaxed = pool, True
    cand = sorted(cand, key=lambda q: q["itpk"])[:3]
    notes = ["Skor tidak memuat jumlah lowongan dan biaya hidup.",
             "Provinsi klaster K4 tidak disarankan karena skor rendahnya mencerminkan pendidikan dasar yang rendah, bukan peluang kerja."]
    if relaxed:
        notes.insert(0, "Tidak ada cukup provinsi dengan UMP setara, jadi syarat UMP dilonggarkan.")
    if education != "sma":
        notes.append("Untuk Diploma dan S1, provinsi bertipe pengangguran terdidik dikeluarkan (aturan sederhana tim).")
    tujuan = [{**q, "alasan": "Persaingan lebih longgar" + (" dan UMP setara atau lebih tinggi." if q["ump"] >= me["ump"] else ".")}
              for q in cand]
    return {"asal": me, "pendidikan": C.EDUCATION[education], "tujuan": tujuan, "catatan": notes, "dilonggarkan": relaxed}


# ----------------------------------------------------------------------------- AI payload
def ai_payload(b: Bundle, name: str, scenario: dict | None = None) -> dict:
    d = detail(b, name)
    pr = peers(b, name)
    payload = {
        "provinsi": name,
        "tahun_baseline": 2025,
        "klaster_persaingan": f"{d['klaster_info']['kode']} {d['klaster_info']['nama']}",
        "skor_itpk": round(d["itpk"], 1),
        "status": d["status"],
        "peringkat_nasional": d["peringkat"],
        "jumlah_provinsi": len(b.names),
        "indikator_aktual": {k: round(v["nilai"], C.INDICATORS[k]["dec"]) for k, v in d["indikator"].items()},
        "median_nasional": {k: round(v["median"], C.INDICATORS[k]["dec"]) for k, v in d["indikator"].items()},
        "selisih_terhadap_median": {k: round(v["selisih"], C.INDICATORS[k]["dec"]) for k, v in d["indikator"].items()},
        "tren_tpt_2021_2025": [round(x, 2) for x in d["tren"]["tpt"]] if name not in TREND_BREAK else None,
        "perubahan_tpt_2021_2025": None if d["perubahan_tpt_2021_2025"] is None else round(d["perubahan_tpt_2021_2025"], 2),
        "tipe_masalah_aturan": d["tipe_masalah"]["tipe"],
        "penjelasan_tipe_masalah": d["tipe_masalah"]["penjelasan"],
        "flag_kualitas_data": d["catatan_data"],
        "provinsi_sejenis": [{"nama": p["nama"], "skor_itpk": round(p["itpk"], 1)} for p in pr["sejenis"]],
        "rata_rata_klaster": {k: round(v, C.INDICATORS[k]["dec"] if k != "itpk" else 1)
                              for k, v in b.cluster_means[d["klaster"]]["rata"].items()},
        "skenario_simulasi_pengguna": None,
    }
    if scenario:
        sim = simulate(b, name, scenario["ump_pct"], scenario["rls"], scenario["ipm"], scenario["tpak"])
        payload["skenario_simulasi_pengguna"] = {
            "kenaikan_ump_persen": scenario["ump_pct"], "tambahan_rls_tahun": scenario["rls"],
            "tambahan_ipm_poin": scenario["ipm"], "tambahan_tpak_poin": scenario["tpak"],
            "skor_itpk_sebelum": round(sim["sebelum"]["itpk"], 1), "skor_itpk_sesudah": round(sim["sesudah"]["itpk"], 1),
            "peringkat_sesudah": sim["sesudah"]["peringkat"],
            "peringatan": [w["pesan"] for w in sim["peringatan"]]}
    return payload
