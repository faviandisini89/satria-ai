"""AI Copilot: data-grounded generation, validation, bounded retries, and rule-based fallback."""
from __future__ import annotations

import re
import time
from typing import Optional

from pydantic import ValidationError

from .. import analytics as A
from ..config import Settings
from ..schemas import ChatMessage, PolicyBrief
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
