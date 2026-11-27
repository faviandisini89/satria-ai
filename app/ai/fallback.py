"""Rule-based brief and chat used when the AI is unavailable, plus the markdown renderer."""
from __future__ import annotations

from typing import Optional

from .. import analytics as A
from .. import constants as C


def val(key: str, x: float) -> str:
    meta = C.INDICATORS[key]
    s = f"{x:.{meta['dec']}f}".replace(".", ",")
    unit = meta["unit"]
    if not unit:
        return s
    return s + unit if unit == "%" else f"{s} {unit}"


def _better_when_higher(key: str) -> bool:
    return key in ("ipm", "ump", "tpak")


def rule_based_brief(b: A.Bundle, name: str, scenario: Optional[dict] = None) -> dict:
    d = A.detail(b, name)
    k = d["klaster"]
    info = C.CLUSTERS[k]
    ind = d["indikator"]
    sims = A.simulate(b, name, **scenario) if scenario else None

    sd = {key: max(float(b.df[b.df.TAHUN == 2025][col].std(ddof=0)), 1e-9)
          for key, col in (("tpt", "TPT"), ("ipm", "IPM"), ("rls", "RLS"), ("tpak", "TPAK"), ("ump", "UMP"), ("gini", "GINI"))}
    sd["ump"] /= 1e6
    ranked = sorted(ind, key=lambda x: abs(ind[x]["selisih"]) / sd[x], reverse=True)[:3]
    bukti = [{"indikator": C.INDICATORS[x]["short"], "nilai": val(x, ind[x]["nilai"]),
              "pembanding": "median nasional " + val(x, ind[x]["median"])} for x in ranked]

    matrix = []
    for a in C.PLAYBOOK[k]:
        dasar = "; ".join(f"{C.INDICATORS[x]['short']} {val(x, ind[x]['nilai'])}" for x in a["dasar"])
        matrix.append({key: a[key] for key in ("pilar", "aksi", "pelaksana", "jangka_waktu", "sumber_pendanaan",
                                                 "risiko", "indikator_pemantauan")} | {"dasar_data": dasar})

    good, bad = [], []
    for x, v in ind.items():
        better = (v["selisih"] > 0) if _better_when_higher(x) else (v["selisih"] < 0)
        if v["selisih"] == 0:
            continue
        line = f"{C.INDICATORS[x]['label']} {val(x, v['nilai'])} ({v['arah']} median {val(x, v['median'])})"
        (good if better else bad).append(line)
    peer = A.peers(b, name)
    stories = ", ".join(s["nama"] for s in peer["cerita_sukses"][:3])
    threats = [w["pemicu"] for w in (sims["peringatan"] if sims else [])] + [n for n in d["catatan_data"]]
    swot = {
        "kekuatan": good[:3] or ["Tidak ada indikator yang lebih baik dari median nasional."],
        "kelemahan": bad[:3] or ["Tidak ada indikator yang lebih buruk dari median nasional."],
        "peluang": [f"Belajar dari provinsi sejenis: {', '.join(p['nama'] for p in peer['sejenis'])}.",
                    f"Praktik dari provinsi dengan penurunan TPT terbesar 2021 sampai 2025: {stories}."],
        "ancaman": threats[:3] or ["Tekanan persaingan kerja dapat naik bila lapangan kerja formal tidak tumbuh."],
    }

    warnings = []
    for w in (sims["peringatan"] if sims else []):
        warnings.append({"level": "MERAH" if w["level"] == "Siaga" else "KUNING", "pesan": w["pesan"], "pemicu": w["pemicu"]})

    summary = (f"{name} berskor ITPK {A._f(d['itpk'])} ({d['status']}), peringkat {d['peringkat']} dari {len(b.names)}, "
               f"klaster {info['kode']} {info['nama']}. Tipe masalah menurut aturan sederhana: {d['tipe_masalah']['tipe']}.")
    if sims:
        summary += (f" Pada skenario yang diuji, skor ITPK bergeser dari {A._f(sims['sebelum']['itpk'])} "
                    f"menjadi {A._f(sims['sesudah']['itpk'])}.")
    limits = ("Draf disusun dari aturan per klaster dan angka BPS 2025; bukan evaluasi program yang sudah berjalan. "
              "Proyeksi bersifat asosiasi historis, bukan bukti sebab-akibat.")
    if d["catatan_data"]:
        limits += " Catatan data: " + " ".join(d["catatan_data"])
    return {"ringkasan_eksekutif": summary,
            "diagnosis": {"tipe": d["tipe_masalah"]["tipe"], "penjelasan": d["tipe_masalah"]["penjelasan"], "bukti_data": bukti},
            "matriks_3k": matrix, "swot": swot, "peringatan_dini": warnings, "catatan_keterbatasan": limits}


def fallback_chat(b: A.Bundle, name: str, question: str) -> str:
    d = A.detail(b, name)
    q = question.lower()
    ind = d["indikator"]
    if any(w in q for w in ("ump", "upah")):
        a = b.assoc["ump_pct"]
        return (f"UMP {name} {val('ump', ind['ump']['nilai'])}, {ind['ump']['arah']} median nasional {val('ump', ind['ump']['median'])}. "
                f"Secara historis kenaikan UMP berasosiasi lemah dengan TPT yang sedikit lebih tinggi "
                f"(sekitar {A._f(a['beta'], 3)} poin per 1% kenaikan, p {A._f(a['p'], 3)}); ini bukan hubungan sebab-akibat.")
    if any(w in q for w in ("contoh", "sejenis", "belajar", "mirip")):
        p = A.peers(b, name)
        return ("Provinsi dengan profil paling mirip: " + ", ".join(f"{x['nama']} (skor {A._f(x['itpk'])})" for x in p["sejenis"])
                + ". Provinsi dengan penurunan TPT terbesar 2021 sampai 2025: "
                + ", ".join(s["nama"] for s in p["cerita_sukses"][:3]) + ".")
    if any(w in q for w in ("perbaiki", "prioritas", "lebih dulu", "fokus")):
        worst = sorted(ind, key=lambda x: (ind[x]["selisih"] if not _better_when_higher(x) else -ind[x]["selisih"]), reverse=True)[:2]
        return ("Indikator yang paling jauh dari kondisi baik terhadap median nasional: "
                + "; ".join(f"{C.INDICATORS[x]['label']} {val(x, ind[x]['nilai'])} (median {val(x, ind[x]['median'])})" for x in worst)
                + f". Rencana aksi utama untuk klaster {C.CLUSTERS[d['klaster']]['kode']} ada pada draf rekomendasi.")
    return (f"{name} berskor ITPK {A._f(d['itpk'])} ({d['status']}), peringkat {d['peringkat']} dari {len(b.names)}. "
            f"{d['tipe_masalah']['penjelasan']}")


def to_markdown(name: str, brief: dict, sumber: str, model: Optional[str], scenario: Optional[dict] = None) -> str:
    origin = (f"Disusun oleh AI ({model}) dan diperiksa terhadap data." if sumber == "ai"
              else "Disusun dengan aturan baku per klaster tanpa AI.")
    lines = [f"# Draf Policy Brief: {name}", "", f"_{origin} Draf perlu diperiksa pejabat teknis sebelum dipakai._", "",
             "## Ringkasan eksekutif", "", brief["ringkasan_eksekutif"], "", "## Diagnosis akar masalah", "",
             f"**{brief['diagnosis']['tipe']}.** {brief['diagnosis']['penjelasan']}", ""]
    lines += [f"- {e['indikator']}: {e['nilai']} ({e['pembanding']})" for e in brief["diagnosis"]["bukti_data"]]
    if scenario:
        lines += ["", "## Skenario yang diuji", "",
                  f"UMP +{scenario['ump_pct']}%, RLS +{scenario['rls']} tahun, IPM +{scenario['ipm']}, TPAK {scenario['tpak']:+} poin."]
    lines += ["", "## Rencana aksi SATRIA 3K", ""]
    for a in brief["matriks_3k"]:
        lines += [f"### {a['pilar']}: {a['aksi']}", "", f"- Pelaksana: {a['pelaksana']}", f"- Jangka waktu: {a['jangka_waktu']}",
                  f"- Sumber pendanaan: {a['sumber_pendanaan']}", f"- Risiko: {a['risiko']}",
                  f"- Indikator pemantauan: {a['indikator_pemantauan']}", f"- Dasar data: {a['dasar_data']}", ""]
    lines += ["## Analisis SWOT", ""]
    for key, title in (("kekuatan", "Kekuatan"), ("kelemahan", "Kelemahan"), ("peluang", "Peluang"), ("ancaman", "Ancaman")):
        lines += [f"**{title}**", ""] + [f"- {x}" for x in brief["swot"][key]] + [""]
    if brief["peringatan_dini"]:
        lines += ["## Peringatan dini", ""] + [f"- {w['level']}: {w['pesan']} (pemicu: {w['pemicu']})" for w in brief["peringatan_dini"]] + [""]
    lines += ["## Catatan keterbatasan", "", brief["catatan_keterbatasan"], "",
              "Dibuat oleh SATRIA-AI. Sumber data: indikator BPS 2021 sampai 2025 yang dikompilasi tim."]
    return "\n".join(lines) + "\n"
