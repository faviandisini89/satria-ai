"""AI Copilot: data-grounded generation, validation, bounded retries, and rule-based fallback."""
from __future__ import annotations

import re
import time
from typing import Optional

from pydantic import ValidationError

from .. import analytics as A
from .. import constants as C
from ..config import Settings
from ..schemas import ChatMessage, JobRecommendOut, PolicyBrief
from . import fallback as F
from .gemini import AIError, GeminiClient, gemini_schema
from .grounding import validate_brief, validate_reply
from .prompts import BRIEF_SYSTEM, brief_user_prompt, chat_system, correction_prompt

MAX_ATTEMPTS = 3
FENCE = re.compile(r"^\s*```(?:json)?\s*|\s*```\s*$", re.IGNORECASE)


def _strip_fences(text: str) -> str:
    return FENCE.sub("", text).strip()


def _content(role: str, text: str) -> dict:
    return {"role": role, "parts": [{"text": text}]}


def _short(err: ValidationError) -> str:
    first = err.errors()[0]
    return f"Format JSON tidak sesuai skema di '{'.'.join(str(p) for p in first['loc'])}': {first['msg']}"


def normalize_chat(messages: list[ChatMessage], limit: int) -> list[dict]:
    """Gemini requires alternating roles that start and end with the user."""
    merged: list[dict] = []
    for m in messages[-limit:]:
        role = "user" if m.role == "user" else "model"
        if merged and merged[-1]["role"] == role:
            merged[-1]["parts"][0]["text"] += "\n" + m.content
        else:
            merged.append(_content(role, m.content))
    while merged and merged[0]["role"] != "user":
        merged.pop(0)
    if not merged or merged[-1]["role"] != "user":
        raise ValueError("Pesan terakhir harus dari pengguna.")
    return merged


class Copilot:
    def __init__(self, bundle: A.Bundle, settings: Settings, client: GeminiClient):
        self.b = bundle
        self.s = settings
        self.client = client

    def _brief_response(self, name: str, brief: dict, sumber: str, scenario: Optional[dict], *, attempts: int,
                        checked: Optional[int], lolos: Optional[bool], issues: list[str], notice: Optional[str],
                        started: float) -> dict:
        model = self.s.gemini_model if sumber == "ai" else None
        return {"provinsi": name, "brief": brief, "sumber": sumber, "model": model, "percobaan": attempts,
                "validasi": {"lolos": lolos, "angka_diperiksa": checked, "masalah": issues},
                "pemberitahuan": notice, "latensi_ms": int((time.monotonic() - started) * 1000),
                "skenario": scenario, "markdown": F.to_markdown(name, brief, sumber, model, scenario)}

    def _fallback_brief(self, name: str, scenario: Optional[dict], notice: str, started: float, attempts: int = 0,
                        issues: Optional[list[str]] = None) -> dict:
        brief = F.rule_based_brief(self.b, name, scenario)
        return self._brief_response(name, brief, "aturan", scenario, attempts=attempts, checked=None, lolos=None,
                                    issues=issues or [], notice=notice, started=started)

    async def brief(self, name: str, scenario: Optional[dict] = None) -> dict:
        started = time.monotonic()
        payload = A.ai_payload(self.b, name, scenario)
        if not self.s.ai_enabled:
            return self._fallback_brief(name, scenario, "Kunci API Gemini belum diatur di server, jadi rekomendasi disusun dengan aturan baku.", started)
        contents = [_content("user", brief_user_prompt(payload))]
        schema = gemini_schema(PolicyBrief)
        issues: list[str] = []
        for attempt in range(1, MAX_ATTEMPTS + 1):
            try:
                res = await self.client.generate(system=BRIEF_SYSTEM, contents=contents, schema=schema)
            except AIError as e:
                return self._fallback_brief(name, scenario, f"{e.user_message} Rekomendasi disusun dengan aturan baku.", started,
                                            attempts=attempt, issues=issues)
            text = _strip_fences(res.text)
            try:
                brief = PolicyBrief.model_validate_json(text).model_dump()
            except (ValidationError, ValueError) as e:
                issues = [_short(e)] if isinstance(e, ValidationError) else ["Jawaban bukan JSON yang valid."]
            else:
                rep = validate_brief(brief, payload)
                if rep.ok:
                    return self._brief_response(name, brief, "ai", scenario, attempts=attempt, checked=rep.checked, lolos=True,
                                                issues=[], notice=None, started=started)
                issues = rep.issues
            contents += [_content("model", res.text), _content("user", correction_prompt(issues))]
        return self._fallback_brief(name, scenario,
                                    f"Jawaban AI belum lolos pemeriksaan data setelah {MAX_ATTEMPTS} percobaan, jadi rekomendasi disusun dengan aturan baku.",
                                    started, attempts=MAX_ATTEMPTS, issues=issues)

    async def chat(self, name: str, messages: list[ChatMessage], scenario: Optional[dict] = None) -> dict:
        started = time.monotonic()
        contents = normalize_chat(messages, self.s.max_chat_turns * 2)
        question = contents[-1]["parts"][0]["text"]

        def fb(notice: str) -> dict:
            return {"balasan": F.fallback_chat(self.b, name, question), "sumber": "aturan", "model": None,
                    "validasi": {"lolos": None, "angka_diperiksa": None, "masalah": []}, "pemberitahuan": notice,
                    "latensi_ms": int((time.monotonic() - started) * 1000)}

        if not self.s.ai_enabled:
            return fb("Kunci API Gemini belum diatur di server, jadi jawaban disusun dengan aturan baku.")
        payload = A.ai_payload(self.b, name, scenario)
        system = chat_system(payload)
        issues: list[str] = []
        res = None
        for attempt in range(2):
            try:
                res = await self.client.generate(system=system, contents=contents, temperature=0.3, max_output_tokens=1500)
            except AIError as e:
                return fb(f"{e.user_message} Jawaban disusun dengan aturan baku.")
            rep = validate_reply(res.text, payload)
            if rep.ok:
                return {"balasan": res.text.strip(), "sumber": "ai", "model": self.s.gemini_model,
                        "validasi": {"lolos": True, "angka_diperiksa": rep.checked, "masalah": []}, "pemberitahuan": None,
                        "latensi_ms": int((time.monotonic() - started) * 1000)}
            issues = rep.issues
            contents = contents + [_content("model", res.text), _content("user", correction_prompt(issues))]
        assert res is not None
        return {"balasan": res.text.strip(), "sumber": "ai", "model": self.s.gemini_model,
                "validasi": {"lolos": False, "angka_diperiksa": rep.checked, "masalah": issues},
                "pemberitahuan": "Beberapa angka dalam jawaban ini tidak dapat dicocokkan dengan data. Periksa sebelum dipakai.",
                "latensi_ms": int((time.monotonic() - started) * 1000)}

    async def recommend_jobs(self, origin: str, education: str, bidang: str) -> dict:
        started = time.monotonic()
        bidang = re.sub(r"[\r\n\t\x00-\x1f\x7f]+", " ", bidang).strip()[:120]
        mob = A.mobility(self.b, origin, education)
        targets = mob["tujuan"] or [mob["asal"]]
        edu_label = C.EDUCATION.get(education, education)

        def fallback(notice: Optional[str] = None) -> dict:
            roles = []
            level = {"sma": "Operator / Staf Pemula", "dip": "Teknisi / Staf Madya", "s1": "Analis / Spesialis"}.get(education, "Staf")
            for i, t in enumerate(targets[:3]):
                roles.append({
                    "posisi": f"{level} {bidang}" if i == 0 else (f"Koordinator {bidang}" if i == 1 else f"Asisten Operasional {bidang}"),
                    "provinsi_cocok": t["nama"],
                    "alasan": f"Persaingan di {t['nama']} berstatus {t['status']} (ITPK {t['itpk']:.0f}, UMP Rp {t['ump']:.2f} jt) sehingga peluang masuk di bidang {bidang} relatif terbuka.",
                    "keterampilan": [f"Dasar {bidang}", "Komunikasi & kerja tim", "Pengolahan data / administrasi"],
                    "kata_kunci": f"{bidang} {level.split('/')[0].strip()}".strip()[:40],
                })
            return {
                "bidang": bidang,
                "pendidikan": edu_label,
                "sumber": "aturan",
                "model": None,
                "pemberitahuan": notice,
                "hasil": {
                    "ringkasan": f"Rekomendasi awal posisi di bidang {bidang} untuk lulusan {edu_label} dengan target utama {', '.join(t['nama'] for t in targets)}.",
                    "rekomendasi_posisi": roles,
                    "tips_lamaran": "Sesuaikan CV dengan kata kunci posisi di atas, lalu cek lowongan aktif langsung melalui tautan portal kerja resmi di bawah setiap kartu.",
                },
                "latensi_ms": int((time.monotonic() - started) * 1000),
            }

        if not self.s.ai_enabled:
            return fallback("Kunci API Gemini belum diatur di server, jadi rekomendasi peran disusun dengan aturan baku.")

        prov_lines = "\n".join(
            f"- {t['nama']}: status {t['status']}, ITPK {t['itpk']:.1f}, UMP Rp {t['ump']:.2f} juta"
            for t in targets
        )
        system = (
            "Anda asisten karier berbasis data pasar kerja Indonesia. "
            "Tugas Anda memberi rekomendasi POSISI/PERAN KERJA yang realistis untuk bidang dan pendidikan pengguna di provinsi tujuan yang diberikan. "
            "JANGAN mengarang nama perusahaan, gaji pasti, atau mengklaim ada lowongan aktif tertentu. "
            "Gunakan bahasa Indonesia yang ringkas, praktis, dan ramah pencari kerja."
        )
        user_msg = (
            f"Provinsi asal: {mob['asal']['nama']}\n"
            f"Pendidikan terakhir: {edu_label}\n"
            f"Bidang pekerjaan diminati: {bidang}\n"
            f"Provinsi tujuan potensial:\n{prov_lines}\n\n"
            "Berikan 3 sampai 5 rekomendasi posisi kerja yang sesuai beserta kata kunci singkat untuk dicari di portal lowongan."
        )
        try:
            res = await self.client.generate(
                system=system,
                contents=[_content("user", user_msg)],
                schema=gemini_schema(JobRecommendOut),
                temperature=0.3,
                max_output_tokens=1500,
            )
            parsed = JobRecommendOut.model_validate_json(_strip_fences(res.text)).model_dump()
            return {
                "bidang": bidang,
                "pendidikan": edu_label,
                "sumber": "ai",
                "model": self.s.gemini_model,
                "pemberitahuan": None,
                "hasil": parsed,
                "latensi_ms": int((time.monotonic() - started) * 1000),
            }
        except (AIError, ValidationError, ValueError) as e:
            msg = e.user_message if isinstance(e, AIError) else "Jawaban AI tidak sesuai format."
            return fallback(f"{msg} Rekomendasi peran disusun dengan aturan baku.")

    async def job_chat(self, origin: str, education: str, bidang: str, messages: list[ChatMessage]) -> dict:
        started = time.monotonic()
        contents = normalize_chat(messages, self.s.max_chat_turns * 2)
        question = contents[-1]["parts"][0]["text"]
        mob = A.mobility(self.b, origin, education)
        targets = mob["tujuan"] or [mob["asal"]]
        edu_label = C.EDUCATION.get(education, education)
        bidang_txt = re.sub(r"[\r\n\t\x00-\x1f\x7f]+", " ", bidang).strip()[:120] or "umum"

        def fb(notice: str) -> dict:
            top = targets[0]
            reply = (
                f"Berdasarkan data pasar kerja untuk lulusan {edu_label} di bidang {bidang_txt}, "
                f"provinsi asal {mob['asal']['nama']} memiliki ITPK {mob['asal']['itpk']:.0f} ({mob['asal']['status']}, UMP Rp {mob['asal']['ump']:.2f} jt). "
                f"Target utama yang lebih longgar adalah {', '.join(t['nama'] for t in targets[:3])} "
                f"(misalnya {top['nama']} dengan ITPK {top['itpk']:.0f} dan UMP Rp {top['ump']:.2f} jt). "
                "Fokuskan CV pada keterampilan inti yang terukur, siapkan portofolio/sertifikat relevan, "
                "dan gunakan tautan portal kerja (Karirhub, JobStreet, LinkedIn, Glints) untuk mengecek lowongan aktif."
            )
            return {"balasan": reply, "sumber": "aturan", "model": None, "pemberitahuan": notice,
                    "latensi_ms": int((time.monotonic() - started) * 1000)}

        if not self.s.ai_enabled:
            return fb("Kunci API Gemini belum diatur di server, jadi jawaban disusun dengan aturan baku.")

        prov_lines = "\n".join(
            f"- {t['nama']}: status {t['status']}, ITPK {t['itpk']:.1f}, UMP Rp {t['ump']:.2f} jt"
            for t in targets
        )
        system = (
            "Anda konsultan karier dan ketenagakerjaan Indonesia untuk pencari kerja.\n"
            f"Konteks pengguna:\n"
            f"- Provinsi asal: {mob['asal']['nama']} (ITPK {mob['asal']['itpk']:.1f}, status {mob['asal']['status']}, UMP Rp {mob['asal']['ump']:.2f} jt)\n"
            f"- Pendidikan terakhir: {edu_label}\n"
            f"- Bidang diminati: {bidang_txt}\n"
            f"- Provinsi tujuan potensial dari data:\n{prov_lines}\n\n"
            "Aturan: Jawab pertanyaan pengguna secara praktis, empatik, dan ringkas dalam bahasa Indonesia "
            "(strategi melamar, CV, persiapan skill, atau perbandingan provinsi tujuan). "
            "JANGAN mengarang nama perusahaan tertentu, nomor kontak HR, atau mengklaim ada lowongan aktif spesifik. "
            "Jika ditanya di luar topik karier/pekerjaan/mobilitas kerja, arahkan kembali dengan sopan."
        )
        try:
            res = await self.client.generate(system=system, contents=contents, temperature=0.35, max_output_tokens=1200)
            return {"balasan": res.text.strip(), "sumber": "ai", "model": self.s.gemini_model,
                    "pemberitahuan": None, "latensi_ms": int((time.monotonic() - started) * 1000)}
        except AIError as e:
            return fb(f"{e.user_message} Jawaban disusun dengan aturan baku.")
