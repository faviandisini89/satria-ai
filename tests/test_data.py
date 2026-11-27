from app import analytics as A


def test_panel_shape(bundle):
    assert bundle.validation["rows"] == 190
    assert bundle.validation["provinces"] == 38
    assert bundle.validation["n_missing"] == 0
    assert bundle.validation["unmapped_provinces"] == []


def test_ln_ump_consistent(bundle):
    assert bundle.validation["ln_vs_log_raw_max_abs_diff"] < 1e-6


def test_flags(bundle):
    assert bundle.flags["salinan_induk"] == 12
    assert len(bundle.flags["gini_2022_ragu"]) == 8
    assert len(bundle.flags["ump_ragu"]) == 5
    assert bundle.flags["wilayah_lama"] == 6


def test_hard_gates_pass(bundle):
    hard = [g for g in bundle.gates if g["level"] == "hard"]
    assert hard and all(g["pass"] for g in hard)


def test_typo_ipm_fixed(bundle):
    d = bundle.df
    assert d[(d.PROVINSI == "Papua Tengah") & (d.TAHUN == 2021)].IPM.iloc[0] == 61.4
    assert d.IPM.min() > 50


def test_comma_gini_cells_kept(bundle):
    d = bundle.df
    assert d[(d.PROVINSI == "Kepulauan Riau") & (d.TAHUN == 2024)].GINI.iloc[0] == 34.9
    assert d[(d.PROVINSI == "Gorontalo") & (d.TAHUN == 2025)].GINI.iloc[0] == 39.2
