"""
앨범 커버 스튜디오 로컬 테스트용 경량 서버 (torch/librosa 등 무거운 패키지 불필요).
    pip install fastapi uvicorn python-multipart
    python dev_cover_server.py        # http://localhost:7861
frontend/.env.local 에 VITE_API_URL=http://localhost:7861 이 설정되어 있어야 합니다.
"""
import json
import os
import threading
from datetime import datetime

import uvicorn
from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware

HERE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(HERE, "main.py"), encoding="utf-8").read()

# .env 로더 + 커버 스튜디오 블록만 추출
loader = src[src.index("def _load_dotenv"):src.index("_load_dotenv()\n") + len("_load_dotenv()\n")]
cover = src[src.index("# 🎨 AI 빅데이터"):src.index('if __name__ == "__main__"')]

app = FastAPI(title="Cover Studio Dev Server")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

ns = {
    "app": app, "Form": Form, "json": json, "os": os, "threading": threading, "datetime": datetime,
    "HTTPException": HTTPException, "Request": Request, "__file__": os.path.join(HERE, "main.py"),
}
exec(loader, ns)
exec(cover, ns)

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=7861)
