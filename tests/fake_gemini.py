"""Helpers that fake the Gemini REST API for tests (no network, no real key)."""
import json
import re

import httpx

from app import analytics as A
from app.ai import fallback as F


def gemini_response(text: str, finish: str = "STOP") -> httpx.Response:
    return httpx.Response(200, json={"candidates": [{"content": {"role": "model", "parts": [{"text": text}]}, "finishReason": finish}],
                                     "usageMetadata": {"totalTokenCount": 123}})


def payload_from_request(request: httpx.Request) -> dict:
    body = json.loads(request.content)
    prompt = body["contents"][0]["parts"][0]["text"]
    start = prompt.index("{")
    return json.loads(prompt[start:])


def valid_brief_for(bundle, payload: dict) -> str:
    brief = F.rule_based_brief(bundle, payload["provinsi"], None)
    return json.dumps(brief, ensure_ascii=False)


def hallucinated(text: str) -> str:
    return re.sub(r"ITPK \d+,\d", "ITPK 99,9", text, count=1)


class Recorder:
    """Transport handler that records requests and replays scripted responses."""

    def __init__(self, script):
        self.script = list(script)
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        item = self.script.pop(0) if len(self.script) > 1 else self.script[0]
        if callable(item):
            item = item(request)
        if isinstance(item, Exception):
            raise item
        return item

    def transport(self):
        return httpx.MockTransport(self)
