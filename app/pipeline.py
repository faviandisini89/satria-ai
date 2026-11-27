#!/usr/bin/env python3
"""
SATRIA-AI core data pipeline (audit + statistics), reproducible end to end.

Usage:
    python satria_pipeline.py Data_Lomba_3_1.csv --out outputs/

Outputs:
    Data_Lomba_3_clean_flagged.csv  clean numeric panel (190 rows) + quality flags
    analysis_results.json           every number quoted in the workflow document

Design rules
    * Never silently impute or coerce. Every correction/flag is explicit.
    * Raw rows are never deleted; analysis sets are filtered by flag columns.
    * LN_UMP is always taken from the ln column, never from raw UMP.
"""
import argparse
import json
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import adjusted_rand_score, mean_absolute_error, r2_score, silhouette_score
from sklearn.model_selection import GroupKFold
from sklearn.preprocessing import StandardScaler

warnings.filterwarnings("ignore")
SEED = 42
IND5 = ["TPT", "IPM", "RLS", "TPAK", "LN_UMP"]          # labour-market indicators
IND6 = IND5 + ["GINI"]
DOB = {"Papua Selatan": "Papua", "Papua Tengah": "Papua",
       "Papua Pegunungan": "Papua", "Papua Barat Daya": "Papua Barat"}
ISLAND = {
    "Sumatra": ["Aceh", "Sumatera Utara", "Sumatera Barat", "Riau", "Jambi", "Sumatera Selatan",
                "Bengkulu", "Lampung", "Bangka Belitung", "Kepulauan Riau"],
    "Jawa": ["DKI Jakarta", "Jawa Barat", "Jawa Tengah", "DI. Yogyakarta", "Jawa Timur", "Banten"],
    "Kalimantan": ["Kalimantan Barat", "Kalimantan Tengah", "Kalimantan Selatan", "Kalimantan Timur",
                   "Kalimantan Utara"],
    "Sulawesi": ["Sulawesi Utara", "Sulawesi Tengah", "Sulawesi Selatan", "Sulawesi Tenggara",
                 "Gorontalo", "Sulawesi Barat"],
    "Sunda Kecil": ["Bali", "Nusa Tenggara Barat", "Nusa Tenggara Timur"],
    "Maluku & Papua": ["Maluku", "Maluku Utara", "Papua Barat", "Papua Barat Daya", "Papua",
                       "Papua Selatan", "Papua Tengah", "Papua Pegunungan"],
}
ISLAND_OF = {p: k for k, v in ISLAND.items() for p in v}
W0 = dict(TPT=.35, RLS=.15, IPM=.10, LN_UMP=.15, nTPAK=.15, GINI=.10)


# ----------------------------------------------------------------------------- loading
def to_num(s):
    """Locale-safe number parser: '3.165.031,00' -> 3165031.0 ; '34,9' -> 34.9 ; '34.9' -> 34.9."""
    if s is None or (isinstance(s, float) and np.isnan(s)):
        return np.nan
    s = str(s).strip()
    if s == "":
        return np.nan
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".")
    elif "," in s:
        s = s.replace(",", ".")
    elif s.count(".") > 1:                       # e.g. '3.165.031' (thousand separators only)
        s = s.replace(".", "")
    return float(s)


def load_raw(path):
    """Find the header row automatically; name the two 'UMP' columns explicitly (raw vs ln)."""
    probe = pd.read_csv(path, header=None, dtype=str)
    hdr = next(i for i in range(8) if "PROVINSI" in [str(x).strip().upper() for x in probe.iloc[i]])
    raw = pd.read_csv(path, header=hdr, dtype=str)
    raw = raw.loc[:, [c for c in raw.columns if not str(c).startswith("Unnamed") or raw[c].notna().any()]]
    cols = list(raw.columns)
    ump_idx = [i for i, c in enumerate(cols) if str(c).upper().startswith("UMP")]
    assert len(ump_idx) == 2, "expected two UMP columns (raw + ln)"
    ren = {cols[ump_idx[0]]: "UMP", cols[ump_idx[1]]: "LN_UMP"}
    gini = [c for c in cols if "GINI" in str(c).upper()][0]
    ren[gini] = "GINI"
    raw = raw.rename(columns=ren)
    df = raw[["TAHUN", "PROVINSI", "TPT", "IPM", "RLS", "TPAK", "UMP", "LN_UMP", "GINI"]].dropna(subset=["PROVINSI"]).copy()
    for c in ["TPT", "IPM", "RLS", "TPAK", "UMP", "LN_UMP", "GINI"]:
        df[c] = df[c].map(to_num)
    df["TAHUN"] = df["TAHUN"].astype(int)
    df["PROVINSI"] = df["PROVINSI"].str.strip()
    return df.reset_index(drop=True)


def validate(df):
    out = {
        "rows": int(len(df)), "provinces": int(df.PROVINSI.nunique()),
        "years": sorted(df.TAHUN.unique().tolist()), "n_missing": int(df.isna().sum().sum()),
        "ln_vs_log_raw_max_abs_diff": float((np.log(df.UMP) - df.LN_UMP).abs().max()),
        "unmapped_provinces": sorted(set(df.PROVINSI) - set(ISLAND_OF)),
        "duplicate_prov_year": int(df.duplicated(["PROVINSI", "TAHUN"]).sum()),
    }
    out["ipm_min"] = float(df.IPM.min())
    return out


# ----------------------------------------------------------------------------- flags
def add_flags(df):
    df = df.copy()
    df["salinan_induk"] = 0
    five = ["TPT", "IPM", "RLS", "TPAK", "UMP"]
    for k, par in DOB.items():
        for y in (2021, 2022, 2023):
            a = df[(df.PROVINSI == k) & (df.TAHUN == y)].iloc[0]
            b = df[(df.PROVINSI == par) & (df.TAHUN == y)].iloc[0]
            if all(abs(a[c] - b[c]) < 1e-9 for c in five):
                df.loc[(df.PROVINSI == k) & (df.TAHUN == y), "salinan_induk"] = 1
    g = df.pivot(index="PROVINSI", columns="TAHUN", values="GINI")
    dev = g[2022] - (g[2021] + g[2023]) / 2
    spike = dev.index[(dev.abs() >= 4) & ((g[2021] - g[2023]).abs() <= 2)]
    df["gini_2022_ragu"] = ((df.TAHUN == 2022) & df.PROVINSI.isin(spike)).astype(int)
    # UMP: identical (within Rp1) values across different non-DOB provinces in the same year
    df["ump_ragu"] = 0
    nd = df[~df.PROVINSI.isin(list(DOB) + ["Papua", "Papua Barat"])]
    for y, d in nd.groupby("TAHUN"):
        dup = d[d.UMP.round(0).duplicated(keep=False) & (d.UMP.sub(d.UMP.round(0)).abs() < 0.5)]
        grp = dup.groupby(dup.UMP.round(-1)).PROVINSI.transform("count")
        suspicious = dup[grp >= 3]
        df.loc[suspicious.index, "ump_ragu"] = 1
    # DOB UMP that equals the *other* parent's UMP (possible swap), years >= 2024
    for k, par in DOB.items():
        other = "Papua Barat" if par == "Papua" else "Papua"
        for y in (2024, 2025):
            u = df[(df.PROVINSI == k) & (df.TAHUN == y)].UMP.iloc[0]
            uo = df[(df.PROVINSI == other) & (df.TAHUN == y)].UMP.iloc[0]
            up = df[(df.PROVINSI == par) & (df.TAHUN == y)].UMP.iloc[0]
            if abs(u - uo) < 1.5 and abs(u - up) > 1.5:
                df.loc[(df.PROVINSI == k) & (df.TAHUN == y), "ump_ragu"] = 1
    df["wilayah_lama"] = (df.PROVINSI.isin(["Papua", "Papua Barat"]) & (df.TAHUN <= 2023)).astype(int)
    df["pulau"] = df.PROVINSI.map(ISLAND_OF)
    return df, sorted(spike.tolist())


def quality_gates(df):
    """Automatic gates. 'hard' failures must stop the build; 'warn' items need manual review."""
    rng = {"IPM": (30, 100), "TPT": (0, 30), "TPAK": (40, 100), "RLS": (0, 15), "GINI": (15, 60)}
    g = []
    g.append(("G1 structure 38 provinces x 5 years, no duplicate province-year", "hard",
              len(df) == 190 and df.PROVINSI.nunique() == 38 and not df.duplicated(["PROVINSI", "TAHUN"]).any()))
    g.append(("G2 numeric indicators, zero missing", "hard", int(df[IND6 + ["UMP"]].isna().sum().sum()) == 0))
    g.append(("G3 plausible ranges (IPM 30-100, TPT 0-30, TPAK 40-100, RLS 0-15, Gini 15-60)", "hard",
              all(df[c].between(lo, hi).all() for c, (lo, hi) in rng.items())))
    g.append(("G4 LN_UMP equals ln(UMP) within 1e-6", "hard", bool((np.log(df.UMP) - df.LN_UMP).abs().max() < 1e-6)))
    g.append(("G5 every province mapped to an island (no silent default)", "hard", set(df.PROVINSI) <= set(ISLAND_OF)))
    g.append(("G6 copied-from-parent rows detected == 12", "warn", int(df.salinan_induk.sum()) == 12))
    d = df.sort_values(["PROVINSI", "TAHUN"]); unflagged = 0
    for c in ["TPT", "IPM", "RLS", "TPAK", "LN_UMP", "GINI"]:
        x = d.groupby("PROVINSI")[c].diff(); m = x.median(); mad = (x - m).abs().median() * 1.4826
        big = d[((x - m) / mad).abs() > 6]
        unflagged += int(((big.TAHUN != 2024) & (big.ump_ragu == 0) & (big.gini_2022_ragu == 0)).sum())
    g.append(("G7 robust-z > 6 jumps outside known flags/2024 break (manual review)", "warn", unflagged == 0))
    return [{"gate": a, "level": b, "pass": bool(c)} for a, b, c in g]


# ----------------------------------------------------------------------------- stats helpers
def kmo_bartlett(X):
    R = np.corrcoef(X, rowvar=False)
    n, p = X.shape
    inv = np.linalg.inv(R)
    d = np.sqrt(np.outer(np.diag(inv), np.diag(inv)))
    partial = -inv / d
    np.fill_diagonal(partial, 0)
    r2 = (R - np.eye(p)) ** 2
    kmo_all = r2.sum(0) / (r2.sum(0) + (partial ** 2).sum(0))
    kmo = r2.sum() / (r2.sum() + (partial ** 2).sum())
    chi2 = -(n - 1 - (2 * p + 5) / 6) * np.log(np.linalg.det(R))
    dfree = p * (p - 1) / 2
    return {"kmo": float(kmo), "kmo_per_var": dict(zip(IND5 if p == 5 else IND6, kmo_all.round(3).tolist())),
            "bartlett_chi2": float(chi2), "bartlett_df": int(dfree),
            "bartlett_p": float(1 - stats.chi2.cdf(chi2, dfree))}


def kmo_bartlett_n(X):
    R_ = np.corrcoef(X, rowvar=False); n, p = X.shape; inv = np.linalg.inv(R_)
    d = np.sqrt(np.outer(np.diag(inv), np.diag(inv))); part = -inv / d; np.fill_diagonal(part, 0)
    r2 = (R_ - np.eye(p)) ** 2
    return {"kmo": float(r2.sum() / (r2.sum() + (part ** 2).sum())),
            "bartlett_chi2": float(-(n - 1 - (2 * p + 5) / 6) * np.log(np.linalg.det(R_)))}


def pca_summary(X, names):
    Z = StandardScaler().fit_transform(X)
    p = PCA().fit(Z)
    evr = p.explained_variance_ratio_
    load = pd.DataFrame(p.components_[:2].T, index=names, columns=["PC1", "PC2"])
    if load.loc["TPT", "PC1"] < 0:                     # align sign: PC1 high = high unemployment pressure
        load["PC1"] *= -1
    return {"evr": evr.round(4).tolist(), "evr2": float(evr[:2].sum()),
            "loadings": load.round(3).to_dict()}


def dunn_holm(groups, labels):
    allv = np.concatenate(groups)
    ranks = stats.rankdata(allv)
    n = len(allv)
    idx, mean_rank, sizes = 0, [], []
    for g in groups:
        mean_rank.append(ranks[idx:idx + len(g)].mean()); sizes.append(len(g)); idx += len(g)
    _, counts = np.unique(allv, return_counts=True)
    tie = 1 - (counts ** 3 - counts).sum() / (n ** 3 - n)
    res = []
    for i in range(len(groups)):
        for j in range(i + 1, len(groups)):
            se = np.sqrt((n * (n + 1) / 12) * tie * (1 / sizes[i] + 1 / sizes[j]))
            z = (mean_rank[i] - mean_rank[j]) / se
            res.append([labels[i], labels[j], 2 * (1 - stats.norm.cdf(abs(z)))])
    p = np.array([r[2] for r in res]); order = np.argsort(p); m = len(p); adj = np.empty(m); run = 0
    for rank, o in enumerate(order):
        run = max(run, (m - rank) * p[o]); adj[o] = min(1, run)
    return [{"a": r[0], "b": r[1], "p_raw": float(r[2]), "p_holm": float(a)} for r, a in zip(res, adj)]


def kruskal(values, groups_labels):
    labs = sorted(set(groups_labels))
    gs = [np.array([v for v, g in zip(values, groups_labels) if g == l]) for l in labs]
    H, p = stats.kruskal(*gs)
    n = sum(len(g) for g in gs)
    return {"H": float(H), "p": float(p), "n": int(n), "k": len(labs), "epsilon2": float(H / (n - 1))}, gs, labs


def itpk(df_all, fit_rows, w=W0):
    cols = ["TPT", "RLS", "IPM", "LN_UMP", "TPAK", "GINI"]
    sc = StandardScaler().fit(fit_rows[cols])
    Z = pd.DataFrame(sc.transform(df_all[cols]), columns=cols, index=df_all.index)
    Z["nTPAK"] = -Z["TPAK"]
    raw_all = sum(w[k] * Z[k] for k in w)
    raw_fit = raw_all.loc[fit_rows.index]
    return (raw_all - raw_fit.min()) / (raw_fit.max() - raw_fit.min()) * 100, Z


# ----------------------------------------------------------------------------- main analysis
def run(path, out):
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    R = {}
    df = load_raw(path)
    R["validation"] = validate(df)
    df, gini_spike = add_flags(df)
    R["flags"] = {
        "salinan_induk_rows": int(df.salinan_induk.sum()),
        "salinan_induk_gini_identical": int(sum(
            abs(df[(df.PROVINSI == k) & (df.TAHUN == y)].GINI.iloc[0] - df[(df.PROVINSI == p) & (df.TAHUN == y)].GINI.iloc[0]) < 1e-9
            for k, p in DOB.items() for y in (2021, 2022, 2023))),
        "gini_2022_ragu_provinces": gini_spike,
        "ump_ragu_rows": df[df.ump_ragu == 1][["TAHUN", "PROVINSI"]].values.tolist(),
        "wilayah_lama_rows": int(df.wilayah_lama.sum()),
    }
    R["gates"] = quality_gates(df)
    B = df[df.salinan_induk == 0]                       # primary analysis set (178 rows)
    C = df[df.TAHUN == 2025]                            # 2025 cross-section (38 provinces)
    R["sets"] = {"A_all": int(len(df)), "B_main": int(len(B)), "C_2025": int(len(C))}

    # descriptive facts (national means per year, set B-weighted by province-year)
    R["national_mean"] = df.groupby("TAHUN")[["TPT", "IPM", "RLS", "UMP", "GINI"]].mean().round(2).to_dict()

    # --- skewness / outliers
    sk = {}
    for c in ["TPT", "IPM", "RLS", "TPAK", "UMP", "LN_UMP", "GINI"]:
        z = (C[c] - C[c].mean()) / C[c].std(ddof=0)
        q1, q3 = C[c].quantile([.25, .75]); iqr = q3 - q1
        iqr_out = C[(C[c] > q3 + 1.5 * iqr) | (C[c] < q1 - 1.5 * iqr)].PROVINSI.tolist()
        sk[c] = {"skew": round(float(stats.skew(C[c])), 3), "n_abs_z_gt_2": int((z.abs() > 2).sum()),
                 "iqr_outliers": iqr_out}
    R["skew_outliers_2025"] = sk

    # --- KMO / Bartlett / PCA
    R["kmo_5_2025"] = kmo_bartlett(C[IND5].values)
    R["kmo_5_panelB"] = kmo_bartlett(B[IND5].values)
    R["pca5_2025"] = pca_summary(C[IND5].values, IND5)
    R["pca5_panelB"] = pca_summary(B[IND5].values, IND5)
    R["pca5_panelA"] = pca_summary(df[IND5].values, IND5)
    R["pca6_2025"] = pca_summary(C[IND6].values, IND6)
    R["pca6_panelB"] = pca_summary(B[IND6].values, IND6)
    Z5 = StandardScaler().fit_transform(B[IND5]); p1 = PCA(1).fit(Z5)
    R["pca_user_script_equiv_panelA_5var_pc1_pct"] = round(float(PCA(1).fit(StandardScaler().fit_transform(df[IND5])).explained_variance_ratio_[0] * 100), 2)
    # raw UMP vs ln(UMP) inside the team's PC1 index (all 190 rows, 5 indicators)
    Xr = df[["TPT", "IPM", "RLS", "TPAK", "UMP"]].values
    pr_ = PCA(1).fit(StandardScaler().fit_transform(Xr)); sr = PCA(1).fit_transform(StandardScaler().fit_transform(Xr))[:, 0]
    sl = PCA(1).fit_transform(StandardScaler().fit_transform(df[IND5]))[:, 0]
    R["raw_vs_ln_ump_index"] = {"pc1_pct_raw": round(float(pr_.explained_variance_ratio_[0] * 100), 2),
                                "pc1_pct_ln": R["pca_user_script_equiv_panelA_5var_pc1_pct"],
                                "spearman_scores": round(float(abs(stats.spearmanr(sr, sl)[0])), 4)}
    R["kmo_4_2025_without_ump"] = {k: v for k, v in kmo_bartlett_n(C[["TPT", "IPM", "RLS", "TPAK"]].values).items() if k in ("kmo", "bartlett_chi2")}
    R["corr_ipm_rls_2025"] = round(float(C.IPM.corr(C.RLS)), 3)

    # --- ITPK (fit scaling on set B), PC1 index agreement
    df["ITPK"], Zall = itpk(df, B)
    C = df[df.TAHUN == 2025]; B = df[df.salinan_induk == 0]
    top = C.sort_values("ITPK", ascending=False)
    R["itpk_2025_top5"] = top[["PROVINSI", "ITPK"]].head(5).round(1).values.tolist()
    R["itpk_2025_bottom3"] = top[["PROVINSI", "ITPK"]].tail(3).round(1).values.tolist()
    pc1 = PCA(1).fit_transform(StandardScaler().fit_transform(C[IND5]))[:, 0]
    if np.corrcoef(pc1, C.TPT)[0, 1] < 0:
        pc1 = -pc1
    R["itpk_vs_pc1_5var_spearman_2025"] = round(float(stats.spearmanr(C.ITPK, pc1)[0]), 3)
    rng = np.random.default_rng(1); rhos, tops = [], []
    base_rank = C.ITPK
    for _ in range(1000):
        w = {k: v * rng.uniform(.8, 1.2) for k, v in W0.items()}; s = sum(w.values()); w = {k: v / s for k, v in w.items()}
        alt, _ = itpk(df, B, w); a = alt[C.index]
        rhos.append(stats.spearmanr(base_rank, a)[0]); tops.append(len(set(base_rank.nlargest(5).index) & set(a.nlargest(5).index)))
    R["itpk_sensitivity"] = {"rho_mean": round(float(np.mean(rhos)), 3), "rho_min": round(float(np.min(rhos)), 3),
                             "top5_overlap_mean": float(np.mean(tops)),
                             "equal_weights_rho": round(float(stats.spearmanr(base_rank, itpk(df, B, {k: 1 / 6 for k in W0})[0][C.index])[0]), 3)}

    # --- K-means selection (2025 cross-section), 5 vs 6 variables, stability, island comparison
    def kmeans_block(cols, tag):
        Zc = StandardScaler().fit_transform(C[cols]); res = {"silhouette": {}, "stability_ari": {}}
        for k in range(2, 7):
            km = KMeans(k, n_init=100, random_state=SEED).fit(Zc)
            res["silhouette"][k] = round(float(silhouette_score(Zc, km.labels_)), 3)
        for k in (3, 4, 5):
            ref = KMeans(k, n_init=100, random_state=SEED).fit(Zc); aris = []
            rr = np.random.default_rng(7)
            for _ in range(200):
                ix = rr.choice(len(Zc), len(Zc), replace=True)
                kb = KMeans(k, n_init=10, random_state=int(rr.integers(1e6))).fit(Zc[ix])
                aris.append(adjusted_rand_score(ref.labels_, kb.predict(Zc)))
            res["stability_ari"][k] = round(float(np.mean(aris)), 3)
        km4 = KMeans(4, n_init=100, random_state=SEED).fit(Zc)
        res["k4_sizes"] = sorted(np.bincount(km4.labels_).tolist(), reverse=True)
        return res, km4.labels_, Zc
    R["kmeans_6var"], lab6, Z6 = kmeans_block(IND6, "6")
    R["kmeans_5var"], lab5, Z5c = kmeans_block(IND5, "5")
    R["kmeans_5v6_ari"] = round(float(adjusted_rand_score(lab5, lab6)), 3)
    isl = C.pulau.values
    R["island_vs_kmeans"] = {
        "ari_island_vs_kmeans4_6var": round(float(adjusted_rand_score(isl, lab6)), 3),
        "silhouette_island_partition_6var": round(float(silhouette_score(Z6, pd.factorize(isl)[0])), 3),
        "silhouette_kmeans4_6var": R["kmeans_6var"]["silhouette"][4],
        "eta2_itpk_island": None, "eta2_itpk_kmeans4": None}
    def eta2(y, g):
        y = np.asarray(y); gm = y.mean(); ssb = sum(len(y[g == v]) * (y[g == v].mean() - gm) ** 2 for v in np.unique(g))
        return float(ssb / ((y - gm) ** 2).sum())
    R["island_vs_kmeans"]["eta2_itpk_island"] = round(eta2(C.ITPK.values, isl), 3)
    R["island_vs_kmeans"]["eta2_itpk_kmeans4"] = round(eta2(C.ITPK.values, lab6), 3)
    # k-means(5 var) clusters: Gini is NOT an input -> non-circular external validation
    Cg = C.assign(K5=lab5)
    kw, gs, labs = kruskal(Cg.GINI.values, Cg.K5.values)
    R["kw_gini_by_kmeans5var_2025"] = kw
    C2 = C.assign(K6=lab6); kw2, _, _ = kruskal(C2.ITPK.values, C2.K6.values)
    R["kw_itpk_by_kmeans6var_2025_circular"] = kw2
    km_names = {}
    for k in range(4):
        s = C2[C2.K6 == k]
        km_names[k] = {"n": int(len(s)), "members": sorted(s.PROVINSI.tolist()),
                       "mean": s[["TPT", "RLS", "IPM", "TPAK", "UMP", "GINI", "ITPK"]].mean().round(2).to_dict()}
    R["kmeans4_6var_clusters"] = km_names

    # --- Kruskal-Wallis on Gini by island: pseudo-replication demonstration + Dunn/eps2
    def kw_gini(d, tag):
        return kruskal(d.GINI.values, d.pulau.values)[0]
    pm = B.groupby("PROVINSI").agg(GINI=("GINI", "mean"), pulau=("pulau", "first")).reset_index()
    R["kw_gini_island"] = {"panel_A_190_user_script": kw_gini(df, "A"), "panel_B_178": kw_gini(B, "B"),
                           "province_mean_B_38": kruskal(pm.GINI.values, pm.pulau.values)[0],
                           "cross_section_2025_38": kw_gini(C, "C")}
    _, gs, labs = kruskal(pm.GINI.values, pm.pulau.values)
    R["dunn_gini_island_province_mean"] = [d for d in dunn_holm(gs, labs) if d["p_holm"] < 0.05]
    R["gini_island_medians_province_mean"] = pm.groupby("pulau").GINI.median().round(2).to_dict()
    # Gini 2022 sensitivity (province means with/without 2022, flagged provinces only)
    B_no22 = B[B.TAHUN != 2022]
    pm2 = B_no22.groupby("PROVINSI").agg(GINI=("GINI", "mean"), pulau=("pulau", "first")).reset_index()
    R["kw_gini_island_without_2022"] = kruskal(pm2.GINI.values, pm2.pulau.values)[0]

    # --- Friedman across years (balanced panel; exclude 4 DOB; and also Papua/Papua Barat)
    stable = [p for p in df.PROVINSI.unique() if p not in DOB]
    stable32 = [p for p in stable if p not in ("Papua", "Papua Barat")]
    def friedman(var, provs, years=(2021, 2022, 2023, 2024, 2025)):
        w = df[df.PROVINSI.isin(provs) & df.TAHUN.isin(years)].pivot(index="PROVINSI", columns="TAHUN", values=var)
        chi, p = stats.friedmanchisquare(*[w[y].values for y in years]); n, k = w.shape
        return {"chi2": round(float(chi), 2), "p": float(p), "n": int(n), "k": int(k), "kendall_w": round(float(chi / (n * (k - 1))), 3)}
    df_fr = {}
    for v in ["TPT", "IPM", "RLS", "TPAK", "LN_UMP", "GINI", "ITPK"]:
        df_fr[v] = friedman(v, stable32)
    R["friedman_34_32"] = {"n_provinces_stable": len(stable), "n_provinces_32": len(stable32), "results_n32": df_fr,
                           "gini_n34": friedman("GINI", stable),
                           "gini_without_2022_n32": friedman("GINI", stable32, years=(2021, 2023, 2024, 2025))}

    # --- Anomaly scan: robust z of within-province YoY change
    d = df.sort_values(["PROVINSI", "TAHUN"]).copy(); rows = []
    for c in ["TPT", "IPM", "RLS", "TPAK", "LN_UMP", "GINI"]:
        d["d"] = d.groupby("PROVINSI")[c].diff(); x = d.dropna(subset=["d"])
        med = x.d.median(); mad = (x.d - med).abs().median() * 1.4826
        x = x.assign(rz=(x.d - med) / mad)
        for _, r in x[x.rz.abs() > 6].iterrows():
            rows.append([c, r.PROVINSI, int(r.TAHUN), round(float(r.d), 2), round(float(r.rz), 1)])
    R["anomaly_scan_robust_z_gt6"] = sorted(rows, key=lambda r: -abs(r[4]))[:14]

    # --- Forecasting check on cleaned data (no copied rows / region breaks in lag pairs)
    d = df.sort_values(["PROVINSI", "TAHUN"]).copy()
    for c in IND6:
        d["l_" + c] = d.groupby("PROVINSI")[c].shift(1)
    d["l_flag"] = d.groupby("PROVINSI").salinan_induk.shift(1)
    bad_break = ((d.PROVINSI.isin(["Papua", "Papua Barat"] + list(DOB))) & (d.TAHUN == 2024))
    m = d.dropna(subset=["l_TPT"])
    m = m[(m.salinan_induk == 0) & (m.l_flag == 0) & ~bad_break.loc[m.index]].reset_index(drop=True)
    feat = ["l_" + c for c in IND6]
    tr, te = m[m.TAHUN <= 2024], m[m.TAHUN == 2025]
    rf = RandomForestRegressor(300, random_state=SEED).fit(tr[feat], tr.TPT); p_rf = rf.predict(te[feat])
    sc = StandardScaler().fit(tr[feat]); rd = Ridge(1.0).fit(sc.transform(tr[feat]), tr.TPT); p_rd = rd.predict(sc.transform(te[feat]))
    ev = lambda y, p: {"r2": round(float(r2_score(y, p)), 3), "mae": round(float(mean_absolute_error(y, p)), 3)}
    pr = np.zeros(len(m))
    for a, b in GroupKFold(n_splits=m.PROVINSI.nunique()).split(m, groups=m.PROVINSI):
        pr[b] = RandomForestRegressor(200, random_state=1).fit(m.iloc[a][feat], m.iloc[a].TPT).predict(m.iloc[b][feat])
    imp = pd.Series(rf.feature_importances_, index=feat).sort_values(ascending=False)
    R["models_cleaned"] = {"n_pairs": int(len(m)), "n_train": int(len(tr)), "n_test": int(len(te)),
                           "naive_2025": ev(te.TPT, te.l_TPT), "rf_2025": ev(te.TPT, p_rf), "ridge_2025": ev(te.TPT, p_rd),
                           "lopo_rf": ev(m.TPT, pr), "lopo_naive": ev(m.TPT, m.l_TPT),
                           "corr_pred_change_vs_actual": round(float(np.corrcoef(p_rf - te.l_TPT, te.TPT - te.l_TPT)[0, 1]), 3),
                           "rf_importance": imp.round(3).to_dict()}
    whatif = {}
    for lab, fn in [("UMP+10%", lambda t: t.assign(l_LN_UMP=t.l_LN_UMP + np.log(1.10))),
                    ("UMP+30%", lambda t: t.assign(l_LN_UMP=t.l_LN_UMP + np.log(1.30))),
                    ("RLS+0.5", lambda t: t.assign(l_RLS=t.l_RLS + .5)),
                    ("TPAK+3", lambda t: t.assign(l_TPAK=t.l_TPAK + 3)),
                    ("IPM+2", lambda t: t.assign(l_IPM=t.l_IPM + 2))]:
        whatif[lab] = round(float((rf.predict(fn(te[feat])) - p_rf).mean()), 3)
    R["models_cleaned"]["whatif_mean_dTPT"] = whatif
    # first-difference regression (HC1), cleaned pairs, years >= 2022
    dd = m.copy(); dd["dTPT"] = dd.TPT - dd.l_TPT; dd["dLN_UMP100"] = (dd.LN_UMP - dd.l_LN_UMP) * 100
    for c in ["RLS", "IPM", "TPAK"]:
        dd["d" + c] = dd[c] - dd["l_" + c]
    X = np.c_[np.ones(len(dd)), dd[["dLN_UMP100", "dRLS", "dIPM", "dTPAK"]].values]; y = dd.dTPT.values
    beta = np.linalg.lstsq(X, y, rcond=None)[0]; res = y - X @ beta; n, k = X.shape
    XtXi = np.linalg.inv(X.T @ X); meat = (X * res[:, None]).T @ (X * res[:, None]); V = XtXi @ meat @ XtXi * n / (n - k)
    se = np.sqrt(np.diag(V)); pv = 2 * (1 - stats.t.cdf(np.abs(beta / se), n - k))
    nm = ["const", "dLN_UMP(100x)", "dRLS", "dIPM", "dTPAK"]
    R["delta_regression"] = {"n": int(n), "r2": round(float(1 - res.var() / y.var()), 3),
                             "p": dict(zip(nm, pv.round(3).tolist())), "beta": dict(zip(nm, beta.round(4).tolist())),
                             "ci95": {k: [round(float(b - 1.98 * s_), 4), round(float(b + 1.98 * s_), 4)] for k, b, s_ in zip(nm, beta, se)}}
    # --- descriptive facts used in text (2025 cross-section)
    R["desc_2025"] = {"tpt_median": round(float(C.TPT.median()), 2), "tpt_p75": round(float(C.TPT.quantile(.75)), 2),
                      "corr_tpt": {c: round(float(C.TPT.corr(C[c])), 2) for c in ["TPAK", "RLS", "IPM", "UMP", "GINI"]},
                      "n_tpt_rls_above_median": int(((C.TPT > C.TPT.median()) & (C.RLS > C.RLS.median())).sum())}

    # --- outputs
    cols_out = ["TAHUN", "PROVINSI", "pulau", "TPT", "IPM", "RLS", "TPAK", "UMP", "LN_UMP", "GINI", "ITPK",
                "salinan_induk", "gini_2022_ragu", "ump_ragu", "wilayah_lama"]
    df[cols_out].round(6).to_csv(out / "Data_Lomba_3_clean_flagged.csv", index=False)
    with open(out / "analysis_results.json", "w") as f:
        json.dump(R, f, indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o))
    return R


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("csv"); ap.add_argument("--out", default="outputs")
    a = ap.parse_args()
    res = run(a.csv, a.out)
    print(json.dumps({k: res[k] for k in ("validation", "flags", "sets")}, indent=1, default=str))
