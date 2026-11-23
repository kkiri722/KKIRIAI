"""
라임 체커 로컬 테스트용 초경량 서버 (LAION-CLAP/librosa 로딩 없이 0.5초 내 부팅).
    ..\\ .venv\\Scripts\\python.exe backend\\dev_rhyme_server.py  # http://127.0.0.1:7862
"""
from __future__ import annotations

import os
import sys

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from rhyme_engine import analyze_rhyme_payload  # noqa: E402

app = FastAPI(title="KKIRI AI Rhyme Dev Server")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class RhymeAnalyzeRequest(BaseModel):
    lyrics: str
    bpm: float | None = None
    genre: str | None = None
    lang: str = "ko"


@app.get("/health")
def health():
    return {"status": "ok", "service": "rhyme_dev_server", "port": 7862}


@app.post("/api/analyze-rhyme")
@app.post("/api/check-rhyme")
def analyze_rhyme_endpoint(payload: RhymeAnalyzeRequest):
    try:
        return analyze_rhyme_payload(
            lyrics=payload.lyrics,
            bpm=payload.bpm,
            genre=payload.genre,
            lang=payload.lang,
        )
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"라임 분석 중 오류가 발생했습니다: {exc}")


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=7862)
