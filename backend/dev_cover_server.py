"""
앨범 커버 스튜디오 로컬 테스트용 경량 서버 (torch/librosa 등 무거운 패키지 불필요).
    pip install fastapi uvicorn python-multipart
    python dev_cover_server.py        # http://localhost:7861
frontend/.env.local 에 VITE_API_URL=http://localhost:7861 이 설정되어 있어야 합니다.
"""
from __future__ import annotations

import os
import sys

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import runtime  # noqa: E402, F401
from routers.cover import router as cover_router  # noqa: E402

app = FastAPI(title="Cover Studio Dev Server")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
app.include_router(cover_router)

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=7861)
