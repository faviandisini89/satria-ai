"""Checks that AI text only uses numbers, agencies, and rules that the data supports."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .. import constants as C

NUM_RE = re.compile(r"(?<![\w.,])(\d+(?:[.,]\d+)?)(?![\w])")
LAW_RE = re.compile(r"\b(UU|Undang-Undang|Perpres|Perda|Permen|Permendagri|Inpres|Kepres|Peraturan (?:Pemerintah|Daerah|Menteri|Presiden))\b",
                    re.IGNORECASE)
ALWAYS_OK = {0.0, 6.0, 18.0, 36.0}  # month windows used by jangka_waktu


@dataclass
class Report:
    ok: bool
    checked: int
    issues: list[str] = field(default_factory=list)


def _parse(token: str) -> tuple[float, int]:
    t = token.replace(",", ".")
    dec = len(t.split(".")[1]) if "." in t else 0
    return float(t), dec


def numbers_in(text: str) -> list[tuple[str, float, int]]:
    out = []
    for m in NUM_RE.finditer(text):
        v, d = _parse(m.group(1))
        out.append((m.group(1), v, d))
    return out


def _walk(obj, sink: list[str]) -> None:
    if isinstance(obj, dict):
        for v in obj.values():
            _walk(v, sink)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            _walk(v, sink)
    elif isinstance(obj, str):
        sink.append(obj)


def allowed_numbers(payload) -> set[float]:
    vals: set[float] = set()

    def visit(o):
        if isinstance(o, bool) or o is None:
            return
        if isinstance(o, (int, float)):
            vals.add(abs(float(o)))
        elif isinstance(o, dict):
            for v in o.values():
                visit(v)
        elif isinstance(o, (list, tuple)):
            for v in o:
                visit(v)
        elif isinstance(o, str):
            for _, v, _ in numbers_in(o):
                vals.add(v)

    visit(payload)
    return vals


def _is_grounded(v: float, dec: int, allowed: set[float]) -> bool:
    if v < 10 and dec == 0:
        return True
    if 2000 <= v <= 2035 and dec == 0:
        return True
    if v in ALWAYS_OK and dec == 0:
        return True
    tol = 0.5 * 10 ** (-dec) + 1e-9
    return any(abs(v - a) <= tol for a in allowed)


def check_text(texts: list[str], allowed: set[float]) -> tuple[int, list[str]]:
    checked, bad = 0, []
    for t in texts:
        for raw, v, d in numbers_in(t):
            checked += 1
            if not _is_grounded(v, d, allowed) and raw not in bad:
                bad.append(raw)
    return checked, [f"Angka {b} tidak ditemukan di data yang diberikan." for b in bad]


def validate_brief(brief: dict, payload: dict) -> Report:
    texts: list[str] = []
    _walk(brief, texts)
    checked, issues = check_text(texts, allowed_numbers(payload))
    joined = " ".join(texts)
    if LAW_RE.search(joined):
        issues.append("Teks menyebut peraturan atau dasar hukum yang tidak ada di data.")
    agencies = [a.lower() for a in C.AGENCIES]
    for act in brief.get("matriks_3k", []):
        if not any(a in act.get("pelaksana", "").lower() for a in agencies):
            issues.append(f"Pelaksana '{act.get('pelaksana', '')}' tidak termasuk daftar instansi yang diizinkan.")
    pillars = {a.get("pilar") for a in brief.get("matriks_3k", [])}
    for p in ("Konektivitas", "Kompetensi", "Kapasitas"):
        if p not in pillars:
            issues.append(f"Pilar {p} belum memiliki aksi.")
    return Report(ok=not issues, checked=checked, issues=issues)


def validate_reply(reply: str, payload: dict) -> Report:
    checked, issues = check_text([reply], allowed_numbers(payload))
    if LAW_RE.search(reply):
        issues.append("Jawaban menyebut peraturan atau dasar hukum yang tidak ada di data.")
    return Report(ok=not issues, checked=checked, issues=issues)
