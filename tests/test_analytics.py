import json
from pathlib import Path

import pytest

from app import analytics as A
from app import constants as C

ROOT = Path(__file__).resolve().parent.parent


def test_itpk_matches_audited_pipeline(bundle):
    report = json.loads((ROOT / "data" / "analysis_results.json").read_text())
    top = dict(report["itpk_2025_top5"])
    c = bundle.df[bundle.df.TAHUN == 2025].set_index("PROVINSI")
    for name, score in top.items():
        assert c.loc[name, "ITPK"] == pytest.approx(score, abs=0.06)


def test_cluster_sizes(bundle):
    sizes = sorted(v["n"] for v in bundle.cluster_means.values())
    assert sizes == [2, 9, 11, 16]
    assert bundle.cluster_of["DKI Jakarta"] == 1
    assert bundle.cluster_of["Papua Pegunungan"] == 4
    means = [bundle.cluster_means[k]["rata"]["itpk"] for k in (1, 2, 3, 4)]
    assert means == sorted(means, reverse=True)


def test_medians(bundle):
    assert bundle.medians["tpt"] == pytest.approx(4.19, abs=0.01)


def test_provinces_year_and_rank(bundle):
    p = A.provinces(bundle, 2025)
    assert len(p) == 38
    assert sorted(x["peringkat"] for x in p)[0] == 1
    assert {x["status"] for x in p} <= {"Aman", "Waspada", "Siaga"}
    with pytest.raises(A.NotFound):
        A.provinces(bundle, 1999)


def test_status_thresholds():
    assert A.status_of(39.9) == "Aman" and A.status_of(40) == "Waspada" and A.status_of(65) == "Siaga"


def test_detail_unknown(bundle):
    with pytest.raises(A.NotFound):
        A.detail(bundle, "Atlantis")


def test_trend_not_comparable_for_break_provinces(bundle):
    assert A.detail(bundle, "Papua")["perubahan_tpt_2021_2025"] is None
    assert A.detail(bundle, "Bali")["perubahan_tpt_2021_2025"] == pytest.approx(1.58 - 5.42, abs=0.01)


def test_simulation_zero_is_identity(bundle):
    s = A.simulate(bundle, "Bali", 0, 0, 0, 0)
    assert s["selisih"] == pytest.approx(0, abs=1e-9)
    assert s["peringatan"] == []
    assert s["sebelum"]["itpk"] == s["sesudah"]["itpk"]


def test_simulation_directions(bundle):
    base = A.simulate(bundle, "Jawa Tengah", 0, 0, 0, 0)["sesudah"]["itpk"]
    assert A.simulate(bundle, "Jawa Tengah", 10, 0, 0, 0)["sesudah"]["itpk"] > base
    assert A.simulate(bundle, "Jawa Tengah", 0, 0, 0, 3)["sesudah"]["itpk"] < base


def test_early_warnings(bundle):
    w = A.simulate(bundle, "Jawa Barat", 15, 0, 0, 0)["peringatan"]
    assert any(x["level"] == "Siaga" and "UMP" in x["pemicu"] for x in w)
    w2 = A.simulate(bundle, "Bali", 0, 1.0, 0, 0)["peringatan"]
    assert any("Pendidikan naik" in x["pemicu"] for x in w2)


def test_simulation_tpt_is_baseline_not_effect(bundle):
    a = A.simulate(bundle, "Bali", 20, 1, 3, 5)["tpt"]
    b = A.simulate(bundle, "Bali", 0, 0, 0, 0)["tpt"]
    assert a["baseline_2026"] == b["baseline_2026"] and a["rentang"] > 0


def test_peers(bundle):
    p = A.peers(bundle, "Kepulauan Riau")
    assert len(p["sejenis"]) == 3 and "Kepulauan Riau" not in [x["nama"] for x in p["sejenis"]]
    assert all(0 < x["kemiripan"] <= 100 for x in p["sejenis"])
    assert len(p["cerita_sukses"]) == 5 and not set(x["nama"] for x in p["cerita_sukses"]) & A.TREND_BREAK


def test_mobility_rules(bundle):
    m = A.mobility(bundle, "Jawa Barat", "s1")
    assert len(m["tujuan"]) == 3
    for t in m["tujuan"]:
        assert t["klaster"] != 4 and t["itpk"] < m["asal"]["itpk"]
        assert not (t["tpt"] > bundle.medians["tpt"] and t["rls"] > bundle.medians["rls"])
    with pytest.raises(A.NotFound):
        A.mobility(bundle, "Jawa Barat", "phd")


def test_mobility_lowest_origin_has_no_destination(bundle):
    low = min(A.provinces(bundle), key=lambda p: p["itpk"])["nama"]
    assert A.mobility(bundle, low, "sma")["tujuan"] == []


def test_ai_payload_is_grounded_data_only(bundle):
    p = A.ai_payload(bundle, "Jawa Barat")
    assert p["skor_itpk"] == round(A.detail(bundle, "Jawa Barat")["itpk"], 1)
    assert p["skenario_simulasi_pengguna"] is None
    s = A.ai_payload(bundle, "Jawa Barat", {"ump_pct": 10, "rls": 0, "ipm": 0, "tpak": 0})
    assert s["skenario_simulasi_pengguna"]["skor_itpk_sesudah"] > s["skor_itpk"] - 1
    assert A.ai_payload(bundle, "Papua")["tren_tpt_2021_2025"] is None


def test_quadrant_excludes_breaks(bundle):
    q = A.quadrant(bundle)
    assert len(q) == 38 and sum(1 for x in q if x["kuadran"] is None) == len(A.TREND_BREAK)


def test_assoc_from_data(bundle):
    assert bundle.assoc["n"] > 100 and 0 < bundle.tpt_band < 1
