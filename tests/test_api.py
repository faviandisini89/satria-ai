import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import create_app

from .conftest import no_sleep
from .fake_gemini import Recorder, gemini_response, payload_from_request, valid_brief_for


@pytest.fixture(scope="module")
def plain_client():
    from dataclasses import replace
    from app.config import load_settings
    s = replace(load_settings(), gemini_api_key="", rate_limit_per_min=1000)
    return TestClient(create_app(s))


def test_health_and_meta(plain_client):
    assert plain_client.get("/api/health").json() == {"status": "ok", "ai_aktif": False, "model": None}
    m = plain_client.get("/api/meta").json()
    assert m["jumlah_provinsi"] == 38 and m["ai"]["aktif"] is False and set(m["klaster"]) == {"1", "2", "3", "4"}
    assert m["tahun"] == [2021, 2022, 2023, 2024, 2025] and "ITPK" in m["glosarium"]


def test_provinces_and_detail(plain_client):
    p = plain_client.get("/api/provinces?year=2023").json()
    assert len(p) == 38 and all(x["tahun"] == 2023 for x in p)
    assert plain_client.get("/api/provinces?year=1999").status_code == 404
    d = plain_client.get("/api/provinces/DI.%20Yogyakarta").json()
    assert d["nama"] == "DI. Yogyakarta" and set(d["indikator"]) == {"tpt", "ipm", "rls", "tpak", "ump", "gini"}
    assert plain_client.get("/api/provinces/Atlantis").status_code == 404


def test_analysis_endpoints(plain_client):
    assert len(plain_client.get("/api/analysis/quadrant").json()) == 38
    assert plain_client.get("/api/analysis/correlation").json()[0]["indikator"] == "tpak"
    pca = plain_client.get("/api/analysis/pca").json()
    assert len(pca["titik"]) == 38 and 0.4 < pca["varians"][0] < 0.6
    assert len(plain_client.get("/api/analysis/changes").json()["membaik"]) == 5


def test_simulate_validation(plain_client):
    ok = plain_client.post("/api/simulate", json={"provinsi": "Bali", "ump_pct": 5, "rls": 0.5, "ipm": 1, "tpak": 1})
    assert ok.status_code == 200 and "sesudah" in ok.json()
    bad = plain_client.post("/api/simulate", json={"provinsi": "Bali", "ump_pct": 99, "rls": 0, "ipm": 0, "tpak": 0})
    assert bad.status_code == 422 and "ump_pct" in bad.json()["detail"]
    assert plain_client.post("/api/simulate", json={"provinsi": "Nowhere", "ump_pct": 1, "rls": 0, "ipm": 0, "tpak": 0}).status_code == 404
    assert plain_client.post("/api/simulate", json={}).status_code == 422


def test_peers_mobility(plain_client):
    assert len(plain_client.get("/api/peers/Banten").json()["sejenis"]) == 3
    assert plain_client.post("/api/mobility", json={"asal": "Banten", "pendidikan": "sma"}).status_code == 200
    assert plain_client.post("/api/mobility", json={"asal": "Banten", "pendidikan": "x"}).status_code == 422
    j = plain_client.post("/api/jobs/recommend", json={"asal": "Banten", "pendidikan": "s1", "bidang": "IT & Software"})
    assert j.status_code == 200 and j.json()["sumber"] == "aturan" and len(j.json()["hasil"]["rekomendasi_posisi"]) >= 3
    assert plain_client.post("/api/jobs/recommend", json={"asal": "Banten", "pendidikan": "s1", "bidang": "x"}).status_code == 422


def test_brief_and_chat_fallback_endpoints(plain_client):
    r = plain_client.post("/api/copilot/brief", json={"provinsi": "Banten"}).json()
    assert r["sumber"] == "aturan" and r["markdown"].startswith("# Draf Policy Brief: Banten")
    c = plain_client.post("/api/copilot/chat", json={"provinsi": "Banten", "pesan": [{"role": "user", "content": "Mengapa skor tinggi?"}]})
    assert c.status_code == 200 and c.json()["sumber"] == "aturan"
    assert plain_client.post("/api/copilot/chat", json={"provinsi": "Banten", "pesan": [{"role": "assistant", "content": "x"}]}).status_code == 422
    assert plain_client.post("/api/copilot/chat", json={"provinsi": "Banten", "pesan": [{"role": "user", "content": "x" * 8001}]}).status_code == 422


def test_pdf_endpoint(plain_client):
    brief = plain_client.post("/api/copilot/brief", json={"provinsi": "Banten"}).json()
    r = plain_client.post("/api/brief/pdf", json={"provinsi": "Banten", "brief": brief["brief"], "sumber": "aturan"})
    assert r.status_code == 200 and r.content[:5] == b"%PDF-" and "policy-brief-banten.pdf" in r.headers["content-disposition"]
    bad = plain_client.post("/api/brief/pdf", json={"provinsi": "Banten", "brief": {"x": 1}, "sumber": "aturan"})
    assert bad.status_code == 422


def test_methodology_and_csv(plain_client):
    m = plain_client.get("/api/methodology").json()
    assert m["laporan"]["models_cleaned"]["naive_2025"]["r2"] > 0.9 and m["himpunan"]["B"] == 178
    csv = plain_client.get("/api/export/panel.csv")
    assert csv.status_code == 200 and csv.text.splitlines()[0].startswith("TAHUN,PROVINSI") and len(csv.text.splitlines()) == 191


def test_frontend_served_with_security_headers(plain_client):
    r = plain_client.get("/")
    assert r.status_code == 200 and "SATRIA-AI" in r.text
    assert r.headers["x-content-type-options"] == "nosniff" and "default-src 'self'" in r.headers["content-security-policy"]
    assert plain_client.get("/js/main.js").status_code == 200 and plain_client.get("/css/styles.css").status_code == 200
    assert plain_client.get("/fonts/AtkinsonHyperlegible-Regular.ttf").status_code == 200


def test_end_to_end_with_fake_gemini(settings):
    from app import analytics as A
    bundle_holder = {}

    def reply(req):
        return gemini_response(valid_brief_for(bundle_holder["b"], payload_from_request(req)))

    rec = Recorder([reply])
    app = create_app(settings, transport=rec.transport(), sleep=no_sleep)
    bundle_holder["b"] = app.state.bundle
    c = TestClient(app)
    assert c.get("/api/meta").json()["ai"] == {"aktif": True, "model": "gemini-test"}
    r = c.post("/api/copilot/brief", json={"provinsi": "Jawa Barat", "skenario": {"ump_pct": 10, "rls": 0, "ipm": 0, "tpak": 0}}).json()
    assert r["sumber"] == "ai" and r["validasi"]["lolos"] and r["skenario"]["ump_pct"] == 10
    assert len(rec.requests) == 1


def test_rate_limit(settings):
    from dataclasses import replace
    app = create_app(replace(settings, gemini_api_key="", rate_limit_per_min=3))
    c = TestClient(app)
    codes = [c.post("/api/copilot/brief", json={"provinsi": "Bali"}).status_code for _ in range(5)]
    assert codes[:3] == [200, 200, 200] and codes[3] == 429
    r = c.post("/api/copilot/brief", json={"provinsi": "Bali"})
    assert r.status_code == 429 and "Retry-After" in r.headers and "Terlalu banyak" in r.json()["detail"]
    assert c.get("/api/health").status_code == 200
