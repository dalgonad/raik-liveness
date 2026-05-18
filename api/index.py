from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from urllib.parse import urlencode
import httpx

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

LIVENESS_BASE = "https://liveness.cc"
GUILD_ID = "1337420798754947173"


class TranslateRequest(BaseModel):
    text: str
    target: str = "en"
    source: str = "auto"


class BatchTranslateRequest(BaseModel):
    texts: list[str]
    target: str = "en"
    source: str = "auto"


@app.get("/api/healthz")
async def healthz():
    return {"status": "ok"}


@app.get("/api/sessions")
async def get_sessions():
    async with httpx.AsyncClient() as client:
        resp = await client.get(
            f"{LIVENESS_BASE}/api/transcription/{GUILD_ID}/sessions?limit=20",
            timeout=15.0,
        )
        return resp.json()


@app.get("/api/session/{session_id}/logs")
async def get_session_logs(session_id: int, limit: int = 100):
    async with httpx.AsyncClient() as client:
        resp = await client.get(
            f"{LIVENESS_BASE}/api/transcription/{GUILD_ID}/sessions/{session_id}/logs",
            timeout=15.0,
        )
        return resp.json()


@app.get("/api/session/{session_id}/export")
async def export_session(session_id: int):
    async with httpx.AsyncClient() as client:
        resp = await client.get(
            f"{LIVENESS_BASE}/api/transcription/session/{session_id}/export",
            timeout=30.0,
        )
        return resp.json()


async def _google_translate_batch_direct(texts: list[str], target: str, source: str = "auto") -> list[str]:
    """Translate multiple texts in a single Google Translate API call."""
    async with httpx.AsyncClient() as client:
        form_body = urlencode([("q", t) for t in texts])
        resp = await client.post(
            "https://translate.googleapis.com/translate_a/t",
            params={"client": "gtx", "sl": source, "tl": target},
            content=form_body,
            headers={
                "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36",
                "Content-Type": "application/x-www-form-urlencoded",
            },
            timeout=60.0,
        )
        resp.raise_for_status()
        result = resp.json()

    if isinstance(result, str):
        return [result]
    if isinstance(result, list):
        if result and isinstance(result[0], list):
            return [r[0] if r else "" for r in result]
        return [str(r) for r in result]
    return [""] * len(texts)


@app.post("/api/translate")
async def translate_text(req: TranslateRequest):
    try:
        translated = await _google_translate_batch_direct([req.text], req.target, req.source)
        return {"translated": translated[0] if translated else "", "source": req.source, "target": req.target}
    except Exception as e:
        return {"error": str(e), "translated": "", "source": req.source, "target": req.target}


@app.post("/api/translate/batch")
async def translate_batch(req: BatchTranslateRequest):
    texts = req.texts
    non_empty = [(i, t) for i, t in enumerate(texts) if t.strip()]

    if not non_empty:
        return {"translated": [""] * len(texts), "source": req.source, "target": req.target}

    results = [""] * len(texts)
    non_empty_texts = [t for _, t in non_empty]

    try:
        translated = await _google_translate_batch_direct(non_empty_texts, req.target, req.source)
        for idx, (orig_idx, _) in enumerate(non_empty):
            if idx < len(translated):
                results[orig_idx] = translated[idx]
    except Exception as e:
        return {"error": str(e), "translated": results, "source": req.source, "target": req.target}

    return {"translated": results, "source": req.source, "target": req.target}
