"""SATRIA-AI web server: JSON API plus the static frontend."""
from __future__ import annotations

import io
import json
import time
from collections import defaultdict, deque
from pathlib import Path
from typing import Optional

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from . import analytics as A
from . import constants as C
from .ai.copilot import Copilot, normalize_chat
from .ai.gemini import GeminiClient
from .config import ROOT, Settings, load_settings
from .pdf import render_pdf
from .schemas import BriefIn, ChatIn, JobChatIn, JobRecommendIn, MobilityIn, PdfIn, SimulateIn

FRONTEND = ROOT / "frontend"
REPORT = ROOT / "data" / "analysis_results.json"
GUARDED = ("/api/copilot/", "/api/brief/", "/api/jobs/")


class RateLimiter:
    def __init__(self, per_minute: int):
        self.per_minute = per_minute
        self.hits: dict[str, deque] = defaultdict(deque)

    def check(self, key: str) -> Optional[int]:
        now = time.monotonic()
        if len(self.hits) > 500:
            stale = [k for k, dq in self.hits.items() if not dq or now - dq[-1] > 60]
            for k in stale:
                del self.hits[k]
        q = self.hits[key]
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= self.per_minute:
            return max(1, int(60 - (now - q[0])))
        q.append(now)
        return None


def _client_ip(request: Request) -> str:
    host = request.client.host if request.client else "local"
    if host in ("127.0.0.1", "::1"):
        fwd = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
        if fwd:
            return fwd
        real = request.headers.get("x-real-ip", "").strip()
        if real:
            return real
    return host


def create_app(settings: Optional[Settings] = None, transport: Optional[httpx.AsyncBaseTransport] = None,
               sleep=None) -> FastAPI:
    s = settings or load_settings()
    app = FastAPI(title="SATRIA-AI", version="1.0.0", docs_url="/api/docs", openapi_url="/api/openapi.json")
    bundle = A.build_bundle(s.data_path)
    kwargs = {"sleep": sleep} if sleep else {}
    copilot = Copilot(bundle, s, GeminiClient(s, transport=transport, **kwargs))
    limiter = RateLimiter(s.rate_limit_per_min)
    app.state.bundle, app.state.copilot, app.state.settings = bundle, copilot, s

    @app.middleware("http")
    async def guard(request: Request, call_next):
        if request.method == "POST" and request.url.path.startswith(GUARDED):
            wait = limiter.check(_client_ip(request))
            if wait is not None:
                return JSONResponse({"detail": f"Terlalu banyak permintaan. Coba lagi dalam {wait} detik."}, status_code=429,
                                    headers={"Retry-After": str(wait)})
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["Content-Security-Policy"] = ("default-src 'self'; style-src 'self' 'unsafe-inline'; "
                                                       "img-src 'self' data:; connect-src 'self'; object-src 'none'; "
                                                       "base-uri 'self'; form-action 'self'; frame-ancestors 'none'")
        return response

    @app.exception_handler(A.NotFound)
    async def not_found(_: Request, exc: A.NotFound):
        return JSONResponse({"detail": str(exc)}, status_code=404)

    @app.exception_handler(RequestValidationError)
    async def invalid(_: Request, exc: RequestValidationError):
        first = exc.errors()[0]
        field = ".".join(str(x) for x in first["loc"] if x != "body")
        return JSONResponse({"detail": f"Input tidak valid ({field}): {first['msg']}"}, status_code=422)

    def known(name: str) -> str:
        if name not in C.TILES:
            raise A.NotFound(f"Provinsi tidak ditemukan: {name}")
        return name

    @app.get("/api/health")
    def health():
        return {"status": "ok", "ai_aktif": s.ai_enabled, "model": s.gemini_model if s.ai_enabled else None}

    @app.get("/api/meta")
    def meta():
        return {"tahun": bundle.years, "indikator": C.INDICATORS, "glosarium": C.GLOSSARY,
                "ambang": {"aman_max": C.AMAN_MAX, "waspada_max": C.WASPADA_MAX},
                "bobot": {"TPT": 0.35, "RLS": 0.15, "IPM": 0.10, "ln UMP": 0.15, "TPAK (kebalikan)": 0.15, "Gini": 0.10},
                "klaster": {k: {**v, "n": bundle.cluster_means[k]["n"], "anggota": bundle.cluster_means[k]["anggota"],
                                "rata": bundle.cluster_means[k]["rata"]} for k, v in C.CLUSTERS.items()},
                "median": bundle.medians, "pendidikan": C.EDUCATION, "pertanyaan_saran": C.SUGGESTED_QUESTIONS,
                "ai": {"aktif": s.ai_enabled, "model": s.gemini_model if s.ai_enabled else None},
                "jumlah_provinsi": len(bundle.names), "batas_tpt": bundle.tpt_band}

    @app.get("/api/provinces")
    def provinces(year: int = 2025):
        return A.provinces(bundle, year)

    @app.get("/api/provinces/{name}")
    def province(name: str, year: int = 2025):
        return A.detail(bundle, known(name), year)

    @app.get("/api/analysis/quadrant")
    def quadrant():
        return A.quadrant(bundle)

    @app.get("/api/analysis/correlation")
    def correlation():
        return bundle.corr

    @app.get("/api/analysis/pca")
    def pca():
        return bundle.pca

    @app.get("/api/analysis/changes")
    def changes():
        return A.ranking_changes(bundle)

    @app.post("/api/simulate")
    def simulate(body: SimulateIn):
        return A.simulate(bundle, known(body.provinsi), body.ump_pct, body.rls, body.ipm, body.tpak)

    @app.get("/api/peers/{name}")
    def peers(name: str):
        return A.peers(bundle, known(name))

    @app.post("/api/mobility")
    def mobility(body: MobilityIn):
        return A.mobility(bundle, known(body.asal), body.pendidikan)

    @app.post("/api/jobs/recommend")
    async def recommend_jobs(body: JobRecommendIn):
        return await copilot.recommend_jobs(known(body.asal), body.pendidikan, body.bidang.strip())

    @app.post("/api/jobs/chat")
    async def job_chat(body: JobChatIn):
        try:
            normalize_chat(body.pesan, s.max_chat_turns * 2)
        except ValueError as e:
            raise HTTPException(422, str(e))
        return await copilot.job_chat(known(body.asal), body.pendidikan, body.bidang.strip(), body.pesan)

    @app.post("/api/copilot/brief")
    async def brief(body: BriefIn):
        scenario = body.skenario.model_dump() if body.skenario else None
        return await copilot.brief(known(body.provinsi), scenario)

    @app.post("/api/copilot/chat")
    async def chat(body: ChatIn):
        scenario = body.skenario.model_dump() if body.skenario else None
        try:
            normalize_chat(body.pesan, s.max_chat_turns * 2)
        except ValueError as e:
            raise HTTPException(422, str(e))
        return await copilot.chat(known(body.provinsi), body.pesan, scenario)

    @app.post("/api/brief/pdf")
    def brief_pdf(body: PdfIn):
        scenario = body.skenario.model_dump() if body.skenario else None
        data = render_pdf(bundle, known(body.provinsi), body.brief.model_dump(), body.sumber, body.model, scenario)
        fname = "policy-brief-" + "".join(c if c.isalnum() else "-" for c in body.provinsi.lower()) + ".pdf"
        return Response(data, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{fname}"'})

    @app.get("/api/methodology")
    def methodology():
        report = json.loads(REPORT.read_text(encoding="utf-8")) if REPORT.exists() else None
        keep = ("kmo_5_2025", "pca6_2025", "pca5_2025", "itpk_sensitivity", "itpk_vs_pc1_5var_spearman_2025", "kmeans_6var",
                "kmeans_5var", "kmeans_5v6_ari", "island_vs_kmeans", "kw_gini_island", "friedman_34_32", "models_cleaned",
                "delta_regression", "skew_outliers_2025")
        return {"gerbang": bundle.gates, "flag": bundle.flags, "validasi": bundle.validation,
                "himpunan": {"A": 190, "B": 178, "C": 38},
                "asosiasi": bundle.assoc, "batas_tpt": bundle.tpt_band,
                "laporan": {k: report[k] for k in keep if k in report} if report else None}

    @app.get("/api/export/panel.csv")
    def export_csv():
        cols = ["TAHUN", "PROVINSI", "pulau", "TPT", "IPM", "RLS", "TPAK", "UMP", "LN_UMP", "GINI", "ITPK",
                "salinan_induk", "gini_2022_ragu", "ump_ragu", "wilayah_lama"]
        buf = io.StringIO()
        bundle.df[cols].round(6).to_csv(buf, index=False)
        return Response(buf.getvalue(), media_type="text/csv",
                        headers={"Content-Disposition": 'attachment; filename="satria-panel-bersih.csv"'})

    @app.get("/")
    def index():
        return FileResponse(FRONTEND / "index.html")

    app.mount("/", StaticFiles(directory=FRONTEND), name="frontend")
    return app


app = create_app() if (ROOT / "data" / "Data_Lomba_3_1.csv").exists() and (FRONTEND / "index.html").exists() else None
