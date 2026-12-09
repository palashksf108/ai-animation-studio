"""FastAPI server for AI Animation Studio with Google Sites iframe compatibility."""

from __future__ import annotations

import os
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from backend.job_manager import STEP_ORDER, job_manager
from backend.video_engine import _ffmpeg_exe

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FRONTEND_DIR = os.path.join(BASE_DIR, "frontend")

app = FastAPI(
    title="AI Animation Studio API",
    description="Automatic 20-second 4-scene 2D Animation Generator (Hindi & English) with Google Sites embed support.",
    version="1.0.0",
)

# Allow Google Sites & standalone browser origins cleanly
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)


@app.middleware("http")
async def google_sites_embed_headers(request: Request, call_next):
    response = await call_next(request)
    # Explicitly permit embedding inside Google Sites iframes (including gstatic embed wrapper)
    response.headers["Content-Security-Policy"] = (
        "frame-ancestors 'self' https://sites.google.com https://*.sites.google.com "
        "https://*.googleusercontent.com https://*.google.com https://*.gstatic.com;"
    )
    if "X-Frame-Options" in response.headers:
        del response.headers["X-Frame-Options"]
    return response


class GenerateRequest(BaseModel):
    prompt: str = Field(..., min_length=3, max_length=500)
    language: Literal["hi", "en"] = "hi"
    voice_gender: Literal["male", "female"] = "male"
    aspect_ratio: Literal["16:9", "9:16"] = "16:9"


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "supported_languages": ["hi", "en"],
        "max_duration_seconds": 20,
        "scene_count": 4,
        "ffmpeg_available": os.path.exists(_ffmpeg_exe()),
        "steps": STEP_ORDER,
    }


@app.post("/api/generate")
def generate_animation(req: GenerateRequest):
    try:
        job = job_manager.submit_job(
            prompt=req.prompt,
            language=req.language,
            voice_gender=req.voice_gender,
            aspect_ratio=req.aspect_ratio,
        )
        return JSONResponse(status_code=202, content=job)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/jobs/{job_id}")
def get_job_status(job_id: str):
    job = job_manager.get_public_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Animation job not found.")
    return job


@app.post("/api/jobs/{job_id}/retry")
def retry_job(job_id: str):
    try:
        job = job_manager.retry_job(job_id)
        return JSONResponse(status_code=202, content=job)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Original job not found.") from exc


@app.get("/api/jobs/{job_id}/video")
def stream_video(job_id: str):
    mp4_path = job_manager.get_mp4_path(job_id)
    if not mp4_path or not os.path.exists(mp4_path):
        raise HTTPException(status_code=404, detail="Rendered video not ready.")
    return FileResponse(mp4_path, media_type="video/mp4")


@app.get("/api/jobs/{job_id}/download")
def download_video(job_id: str):
    mp4_path = job_manager.get_mp4_path(job_id)
    if not mp4_path or not os.path.exists(mp4_path):
        raise HTTPException(status_code=404, detail="Rendered video not ready.")
    return FileResponse(
        mp4_path,
        media_type="video/mp4",
        filename=f"ai-animation-studio-{job_id}.mp4",
    )


app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
