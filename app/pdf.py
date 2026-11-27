"""Policy brief PDF built with fpdf2 core fonts (Latin-1), so no font files are required."""
from __future__ import annotations

from datetime import date
from typing import Optional

from fpdf import FPDF
from fpdf.enums import XPos, YPos

from . import analytics as A
from . import constants as C
from .ai.fallback import val

INK = (31, 36, 48)
MUTED = (86, 96, 109)
TEAL = (14, 106, 98)
RUST = (166, 61, 31)
PAPER = (246, 243, 236)
LINE = (211, 204, 188)
MONTHS = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober", "November", "Desember"]
REPLACE = {"\u2019": "'", "\u2018": "'", "\u201c": '"', "\u201d": '"', "\u2013": "-", "\u2014": "-", "\u2026": "...",
           "\u2265": ">=", "\u2264": "<=", "\u00d7": "x", "\u2022": "-", "\u00b1": "+/-", "\u2192": "-"}


def clean(text: str) -> str:
    for k, v in REPLACE.items():
        text = text.replace(k, v)
    return text.encode("latin-1", "replace").decode("latin-1")


class BriefPDF(FPDF):
    def __init__(self, title: str):
        super().__init__(format="A4", unit="mm")
        self.doc_title = clean(title)
        self.set_auto_page_break(auto=True, margin=18)
        self.set_margins(18, 16, 18)
        self.set_title(self.doc_title)
        self.set_author("SATRIA-AI")

    def header(self):
        self.set_fill_color(*TEAL)
        self.rect(0, 0, 210, 6, "F")
        self.set_y(10)
        self.set_font("Helvetica", "B", 8)
        self.set_text_color(*TEAL)
        self.cell(0, 4, "SATRIA-AI  |  Draf Policy Brief", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.ln(3)

    def footer(self):
        self.set_y(-12)
        self.set_font("Helvetica", "", 7.5)
        self.set_text_color(*MUTED)
        self.cell(0, 4, clean("Draf perlu diperiksa pejabat teknis sebelum dipakai. Sumber data: indikator BPS 2021-2025 yang dikompilasi tim."),
                  align="L")
        self.set_x(-30)
        self.cell(12, 4, f"Hal. {self.page_no()}", align="R")

    def h2(self, text: str):
        self.ln(3)
        self.set_font("Helvetica", "B", 12)
        self.set_text_color(*TEAL)
        self.cell(0, 6, clean(text), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.set_draw_color(*LINE)
        self.line(self.l_margin, self.get_y(), 210 - self.r_margin, self.get_y())
        self.ln(2)

    def para(self, text: str, size: float = 10, color=INK, bold: bool = False):
        self.set_font("Helvetica", "B" if bold else "", size)
        self.set_text_color(*color)
        self.multi_cell(0, 5, clean(text), new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    def bullet(self, text: str):
        self.set_font("Helvetica", "", 10)
        self.set_text_color(*INK)
        self.set_x(self.l_margin + 3)
        self.multi_cell(0, 5, clean("- " + text), new_x=XPos.LMARGIN, new_y=YPos.NEXT)


def _sparkline(pdf: BriefPDF, x: float, y: float, w: float, h: float, values: list[float]) -> None:
    lo, hi = min(values), max(values)
    span = (hi - lo) or 1.0
    pts = [(x + i * w / (len(values) - 1), y + h - (v - lo) / span * h) for i, v in enumerate(values)]
    pdf.set_draw_color(*TEAL)
    pdf.set_line_width(0.6)
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        pdf.line(x1, y1, x2, y2)
    pdf.set_line_width(0.2)


def _fmt_date() -> str:
    t = date.today()
    return f"{t.day} {MONTHS[t.month - 1]} {t.year}"


def render_pdf(b: A.Bundle, name: str, brief: dict, sumber: str, model: Optional[str], scenario: Optional[dict]) -> bytes:
    d = A.detail(b, name)
    pdf = BriefPDF(f"Draf Policy Brief {name}")
    pdf.add_page()

    pdf.set_font("Helvetica", "B", 20)
    pdf.set_text_color(*INK)
    pdf.multi_cell(0, 9, clean(f"Draf Policy Brief: {name}"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    origin = (f"Disusun oleh AI ({model}) dan diperiksa terhadap data." if sumber == "ai"
              else "Disusun dengan aturan baku per klaster tanpa AI.")
    pdf.para(f"{origin}  Tanggal: {_fmt_date()}", 9, MUTED)
    pdf.ln(2)

    pdf.set_fill_color(*PAPER)
    pdf.set_draw_color(*LINE)
    pdf.set_font("Helvetica", "B", 11)
    pdf.set_text_color(*INK)
    pdf.multi_cell(0, 6, clean(f"Skor ITPK {A._f(d['itpk'])}  |  {d['status']}  |  Peringkat {d['peringkat']} dari {len(b.names)}  |  Klaster {d['klaster_info']['kode']}"),
                   border=1, fill=True, new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    pdf.h2("Ringkasan eksekutif")
    pdf.para(brief["ringkasan_eksekutif"])

    pdf.h2("Kondisi saat ini (2025)")
    with pdf.table(col_widths=(50, 30, 40, 30), text_align=("LEFT", "RIGHT", "RIGHT", "LEFT"), line_height=5.5,
                   borders_layout="HORIZONTAL_LINES") as table:
        row = table.row()
        for h in ("Indikator", "Nilai", "Median nasional", "Posisi"):
            row.cell(h, style=None)
        for k, v in d["indikator"].items():
            row = table.row()
            row.cell(clean(C.INDICATORS[k]["label"]))
            row.cell(clean(val(k, v["nilai"])))
            row.cell(clean(val(k, v["median"])))
            row.cell(clean(v["arah"]))
    if d["perubahan_tpt_2021_2025"] is not None:
        pdf.ln(2)
        pdf.para("Tren TPT 2021-2025", 9, MUTED)
        y = pdf.get_y() + 1
        _sparkline(pdf, pdf.l_margin, y, 60, 10, d["tren"]["tpt"])
        pdf.set_y(y + 12)
        pdf.para(clean(f"TPT {A._f(d['tren']['tpt'][0], 2)}% pada 2021 menjadi {A._f(d['tren']['tpt'][-1], 2)}% pada 2025."), 9, MUTED)

    pdf.h2("Diagnosis akar masalah")
    pdf.para(f"{brief['diagnosis']['tipe']}. {brief['diagnosis']['penjelasan']}")
    for e in brief["diagnosis"]["bukti_data"]:
        pdf.bullet(f"{e['indikator']}: {e['nilai']} ({e['pembanding']})")

    if scenario:
        sim = A.simulate(b, name, **scenario)
        pdf.h2("Skenario yang diuji")
        pdf.para(f"UMP +{A._f(scenario['ump_pct'])}%, RLS +{A._f(scenario['rls'])} tahun, IPM +{A._f(scenario['ipm'])} poin, "
                 f"TPAK {scenario['tpak']:+.1f} poin.".replace(".", ","))
        pdf.para(f"Skor ITPK {A._f(sim['sebelum']['itpk'])} menjadi {A._f(sim['sesudah']['itpk'])} "
                 f"({sim['sebelum']['status']} menjadi {sim['sesudah']['status']}); peringkat {sim['sebelum']['peringkat']} menjadi {sim['sesudah']['peringkat']}. "
                 "Proyeksi TPT bukan dampak skenario.")

    pdf.h2("Rencana aksi SATRIA 3K")
    with pdf.table(col_widths=(24, 62, 28, 22, 38), text_align="LEFT", line_height=5, borders_layout="HORIZONTAL_LINES") as table:
        row = table.row()
        for h in ("Pilar", "Aksi", "Pelaksana", "Waktu", "Pendanaan dan pemantauan"):
            row.cell(h)
        for a in brief["matriks_3k"]:
            row = table.row()
            row.cell(clean(a["pilar"]))
            row.cell(clean(a["aksi"] + " Risiko: " + a["risiko"]))
            row.cell(clean(a["pelaksana"]))
            row.cell(clean(a["jangka_waktu"]))
            row.cell(clean(f"{a['sumber_pendanaan']}. Pantau: {a['indikator_pemantauan']}. Dasar: {a['dasar_data']}"))

    pdf.h2("Analisis SWOT")
    for key, title in (("kekuatan", "Kekuatan"), ("kelemahan", "Kelemahan"), ("peluang", "Peluang"), ("ancaman", "Ancaman")):
        pdf.para(title, 10, TEAL, bold=True)
        for item in brief["swot"][key]:
            pdf.bullet(item)

    if brief["peringatan_dini"]:
        pdf.h2("Peringatan dini")
        for w in brief["peringatan_dini"]:
            pdf.para(f"{w['level']}: {w['pesan']}", 10, RUST if w["level"] == "MERAH" else INK)

    pdf.h2("Catatan keterbatasan")
    pdf.para(brief["catatan_keterbatasan"], 9, MUTED)
    return bytes(pdf.output())
