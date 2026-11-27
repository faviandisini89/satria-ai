"""Local stand-in for the Gemini API, for trying the app without a key.

Run:   uvicorn scripts.fake_gemini_server:app --port 8765
Then:  GEMINI_API_KEY=fake GEMINI_BASE_URL=http://127.0.0.1:8765 uvicorn app.main:app

Switch behaviour at runtime with POST /_mode {"mode": "ok|slow|error|quota|hallucinate|invalid_json"}.
"""
import asyncio
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fastapi import FastAPI, Request  # noqa: E402
from fastapi.responses import JSONResponse  # noqa: E402

from app import analytics as A  # noqa: E402
from app.ai import fallback as F  # noqa: E402

app = FastAPI()
STATE = {"mode": "ok", "calls": 0}
BUNDLE = A.build_bundle(ROOT / "data" / "Data_Lomba_3_1.csv")


def reply(text: str) -> dict:
    return {"candidates": [{"content": {"role": "model", "parts": [{"text": text}]}, "finishReason": "STOP"}]}


@app.post("/_mode")
async def set_mode(request: Request):
    STATE["mode"] = (await request.json())["mode"]
    STATE["calls"] = 0
    return STATE


@app.get("/_state")
def state():
    return STATE


@app.post("/v1beta/models/{model}:generateContent")
async def generate(model: str, request: Request):
    STATE["calls"] += 1
    if not request.headers.get("x-goog-api-key"):
        return JSONResponse({"error": {"message": "API key missing"}}, status_code=403)
    mode = STATE["mode"]
    body = await request.json()
    structured = "responseSchema" in body.get("generationConfig", {})
    if mode == "error":
        return JSONResponse({"error": {"message": "backend error"}}, status_code=500)
    if mode == "quota":
        return JSONResponse({"error": {"message": "quota"}}, status_code=429)
    if mode == "slow":
        await asyncio.sleep(4)
    if structured:
        prompt = body["contents"][0]["parts"][0]["text"]
        payload = json.loads(prompt[prompt.index("{"):])
        text = json.dumps(F.rule_based_brief(BUNDLE, payload["provinsi"], None), ensure_ascii=False)
        if mode == "hallucinate":
            text = re.sub(r"ITPK \d+,\d", "ITPK 99,9", text, count=1)
        if mode == "invalid_json":
            text = "{bukan json"
        return reply(text)
    system = body["systemInstruction"]["parts"][0]["text"]
    payload = json.loads(system[system.index("PAYLOAD") + 8:])
    question = body["contents"][-1]["parts"][0]["text"]
    text = (f"Skor ITPK {payload['provinsi']} adalah {payload['skor_itpk']} dengan status {payload['status']}. "
            f"Tipe masalahnya: {payload['tipe_masalah_aturan']}. (Menjawab: {question[:60]})")
    if mode == "hallucinate":
        text = f"Skor ITPK {payload['provinsi']} adalah 88,8."
    return reply(text)
