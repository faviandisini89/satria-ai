import pytest

from app import analytics as A
from app.ai import fallback as F
from app.pdf import clean, render_pdf


def test_clean_latin1():
    assert clean("\u201cuji\u201d \u2013 \u2265 5\u2026") == '"uji" - >= 5...'
    assert clean("日本").encode("latin-1")


@pytest.mark.parametrize("name,scenario", [("Jawa Barat", None), ("Papua", None), ("Bali", {"ump_pct": 5, "rls": 0.5, "ipm": 1, "tpak": 2})])
def test_pdf_renders(bundle, name, scenario):
    brief = F.rule_based_brief(bundle, name, scenario)
    data = render_pdf(bundle, name, brief, "aturan", None, scenario)
    assert data[:5] == b"%PDF-" and len(data) > 4000


def test_pdf_with_ai_label_and_unicode(bundle):
    brief = F.rule_based_brief(bundle, "Bali")
    brief["ringkasan_eksekutif"] = "Ringkasan \u201cuji\u201d dengan \u2013 tanda dan \u2265 simbol."
    assert render_pdf(bundle, "Bali", brief, "ai", "gemini-test", None)[:5] == b"%PDF-"
