"""Minimal Gemini REST client: structured output, retries with backoff, typed errors."""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Optional

import httpx

from ..config import Settings


class AIError(Exception):
    """kind: no_key, auth, quota, timeout, network, server, blocked, empty, bad_request, not_found."""

    def __init__(self, kind: str, user_message: str, status: Optional[int] = None):
        super().__init__(user_message)
        self.kind = kind
        self.user_message = user_message
        self.status = status


@dataclass
class GenResult:
    text: str
    finish_reason: Optional[str]
    usage: dict
    latency_ms: int


def gemini_schema(model) -> dict:
    """Convert a pydantic model into the OpenAPI subset accepted by Gemini's responseSchema."""
    schema = model.model_json_schema()
    defs = schema.get("$defs", {})

    def conv(node: dict) -> dict:
        if "$ref" in node:
            node = defs[node["$ref"].split("/")[-1]]
        out: dict[str, Any] = {}
        if "enum" in node:
            out.update(type="string", enum=list(node["enum"]))
        elif node.get("type") == "object":
            out.update(type="object", properties={k: conv(v) for k, v in node["properties"].items()},
                       required=list(node.get("required", [])))
        elif node.get("type") == "array":
            out.update(type="array", items=conv(node["items"]))
            for k in ("minItems", "maxItems"):
                if k in node:
                    out[k] = node[k]
        elif node.get("type") in ("string", "number", "integer", "boolean"):
            out["type"] = node["type"]
        else:
            raise ValueError(f"Unsupported schema node: {node}")
        if "description" in node:
            out["description"] = node["description"]
        return out

    return conv(schema)


_STATUS_MESSAGES = {
    401: ("auth", "Kunci API Gemini ditolak. Periksa GEMINI_API_KEY."),
    403: ("auth", "Kunci API Gemini tidak memiliki izin untuk model ini. Periksa GEMINI_API_KEY dan pengaturan proyeknya."),
    404: ("not_found", "Model Gemini tidak ditemukan. Periksa GEMINI_MODEL terhadap daftar model terbaru."),
}


class GeminiClient:
    def __init__(self, settings: Settings, transport: Optional[httpx.AsyncBaseTransport] = None,
                 sleep: Callable[[float], Awaitable[None]] = asyncio.sleep):
        self.s = settings
        self._transport = transport
        self._sleep = sleep

    @property
    def url(self) -> str:
        return f"{self.s.gemini_base_url}/v1beta/models/{self.s.gemini_model}:generateContent"

    async def generate(self, *, system: str, contents: list[dict], schema: Optional[dict] = None,
                       temperature: float = 0.25, max_output_tokens: int = 4096) -> GenResult:
        if not self.s.ai_enabled:
            raise AIError("no_key", "Kunci API Gemini belum diatur di server.")
        gen_cfg: dict[str, Any] = {"temperature": temperature, "maxOutputTokens": max_output_tokens}
        if schema is not None:
            gen_cfg.update(responseMimeType="application/json", responseSchema=schema)
        body = {"systemInstruction": {"parts": [{"text": system}]}, "contents": contents, "generationConfig": gen_cfg}
        headers = {"x-goog-api-key": self.s.gemini_api_key, "Content-Type": "application/json"}
        attempts = 1 + max(0, self.s.ai_max_retries)
        last: Optional[AIError] = None
        started = time.monotonic()
        async with httpx.AsyncClient(timeout=self.s.ai_timeout_s, transport=self._transport) as client:
            for i in range(attempts):
                try:
                    resp = await client.post(self.url, json=body, headers=headers)
                except httpx.TimeoutException:
                    last = AIError("timeout", "Gemini tidak merespons tepat waktu.")
                except httpx.HTTPError:
                    last = AIError("network", "Server tidak dapat menghubungi Gemini. Periksa koneksi internet server.")
                else:
                    if resp.status_code == 200:
                        return self._parse(resp, started)
                    last = self._status_error(resp)
                    if last.kind not in ("quota", "server"):
                        raise last
                if i < attempts - 1:
                    await self._sleep(min(0.8 * 2 ** i, 8.0))
        assert last is not None
        raise last

    def _status_error(self, resp: httpx.Response) -> AIError:
        code = resp.status_code
        if code in _STATUS_MESSAGES:
            kind, msg = _STATUS_MESSAGES[code]
            return AIError(kind, msg, code)
        if code == 429:
            return AIError("quota", "Batas penggunaan Gemini tercapai. Coba lagi beberapa saat lagi.", code)
        if code >= 500:
            return AIError("server", "Layanan Gemini sedang bermasalah.", code)
        detail = ""
        try:
            detail = resp.json().get("error", {}).get("message", "")
        except ValueError:
            pass
        return AIError("bad_request", f"Permintaan ke Gemini ditolak. {detail[:160]}".strip(), code)

    def _parse(self, resp: httpx.Response, started: float) -> GenResult:
        try:
            data = resp.json()
        except ValueError:
            raise AIError("empty", "Respons Gemini tidak dapat dibaca.", 200)
        if (data.get("promptFeedback") or {}).get("blockReason"):
            raise AIError("blocked", "Permintaan diblokir oleh filter keamanan Gemini.", 200)
        cands = data.get("candidates") or []
        if not cands:
            raise AIError("empty", "Gemini tidak mengembalikan jawaban.", 200)
        cand = cands[0]
        reason = cand.get("finishReason")
        if reason in ("SAFETY", "RECITATION", "BLOCKLIST", "PROHIBITED_CONTENT", "SPII"):
            raise AIError("blocked", "Jawaban dihentikan oleh filter keamanan Gemini.", 200)
        parts = (cand.get("content") or {}).get("parts") or []
        text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
        if not text.strip():
            raise AIError("empty", "Gemini mengembalikan jawaban kosong.", 200)
        return GenResult(text=text, finish_reason=reason, usage=data.get("usageMetadata") or {},
                         latency_ms=int((time.monotonic() - started) * 1000))
