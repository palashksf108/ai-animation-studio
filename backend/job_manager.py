"""Background job orchestrator for the automatic 20-second 2D animation pipeline."""

from __future__ import annotations

import os
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict

from backend.audio_engine import mix_soundtrack
from backend.story_engine import create_story_plan
from backend.video_engine import render_final_mp4
from backend.voice_engine import generate_voiceover

OUTPUT_ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "outputs")

STEP_ORDER = [
    "Understanding Prompt",
    "Creating Professional Script",
    "Generating Characters",
    "Generating Voiceover",
    "Adding Background Music",
    "Creating Scene 1",
    "Creating Scene 2",
    "Creating Scene 3",
    "Creating Scene 4",
    "Rendering Final Video",
    "Video Ready",
]


class JobManager:
    def __init__(self) -> None:
        os.makedirs(OUTPUT_ROOT, exist_ok=True)
        self._jobs: Dict[str, Dict[str, Any]] = {}
        self._lock = threading.Lock()
        # Keep max_workers=1 so low-RAM hosts never OOM from concurrent renders
        self._executor = ThreadPoolExecutor(max_workers=1)

    def submit_job(
        self, prompt: str, language: str, voice_gender: str = "male", aspect_ratio: str = "16:9"
    ) -> Dict[str, Any]:
        # Validate synchronously so bad inputs return immediate 400 errors
        plan_preview = create_story_plan(prompt, language)
        job_id = uuid.uuid4().hex[:12]

        job = {
            "job_id": job_id,
            "status": "queued",
            "step": "Understanding Prompt",
            "step_index": 0,
            "total_steps": len(STEP_ORDER),
            "progress_pct": 5,
            "prompt": plan_preview["prompt"],
            "language": language,
            "voice_gender": voice_gender if voice_gender in ("male", "female") else "male",
            "aspect_ratio": aspect_ratio if aspect_ratio in ("16:9", "9:16") else "16:9",
            "created_at": time.time(),
            "error": None,
            "plan": None,
            "video_info": None,
            "mp4_path": None,
        }
        with self._lock:
            self._jobs[job_id] = job

        self._executor.submit(self._run_pipeline, job_id)
        return self.get_public_job(job_id)

    def retry_job(self, job_id: str) -> Dict[str, Any]:
        with self._lock:
            old = self._jobs.get(job_id)
            if not old:
                raise KeyError("Job not found")
            prompt = old["prompt"]
            language = old["language"]
            voice_gender = old["voice_gender"]
            aspect_ratio = old["aspect_ratio"]
        return self.submit_job(prompt, language, voice_gender, aspect_ratio)

    def _update(self, job_id: str, **kwargs: Any) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return
            job.update(kwargs)
            if "step" in kwargs and kwargs["step"] in STEP_ORDER:
                idx = STEP_ORDER.index(kwargs["step"])
                job["step_index"] = idx
                job["progress_pct"] = int(round((idx / (len(STEP_ORDER) - 1)) * 100))

    def get_public_job(self, job_id: str) -> Dict[str, Any] | None:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return None
            return {
                "job_id": job["job_id"],
                "status": job["status"],
                "step": job["step"],
                "step_index": job["step_index"],
                "total_steps": job["total_steps"],
                "progress_pct": job["progress_pct"],
                "prompt": job["prompt"],
                "language": job["language"],
                "voice_gender": job["voice_gender"],
                "aspect_ratio": job["aspect_ratio"],
                "error": job["error"],
                "plan": job["plan"],
                "video_info": job["video_info"],
                "video_url": f"/api/jobs/{job_id}/video" if job["status"] == "completed" else None,
                "download_url": f"/api/jobs/{job_id}/download" if job["status"] == "completed" else None,
            }

    def get_mp4_path(self, job_id: str) -> str | None:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job or job["status"] != "completed":
                return None
            return job.get("mp4_path")

    def _run_pipeline(self, job_id: str) -> None:
        work_dir = os.path.join(OUTPUT_ROOT, job_id)
        os.makedirs(work_dir, exist_ok=True)
        try:
            with self._lock:
                job = dict(self._jobs[job_id])

            self._update(job_id, status="processing", step="Understanding Prompt")
            plan = create_story_plan(job["prompt"], job["language"])

            self._update(job_id, step="Creating Professional Script", plan=plan)
            self._update(job_id, step="Generating Characters")

            self._update(job_id, step="Generating Voiceover")
            voice_wav, lipsync_env, voice_name = generate_voiceover(
                scenes=plan["scenes"],
                language=job["language"],
                voice_gender=job["voice_gender"],
                work_dir=work_dir,
            )

            self._update(job_id, step="Adding Background Music")
            mixed_audio_wav = mix_soundtrack(voice_wav=voice_wav, scenes=plan["scenes"], work_dir=work_dir)

            out_mp4 = os.path.join(work_dir, f"ai_animation_{job_id}.mp4")

            def on_scene(scene_num: int) -> None:
                self._update(job_id, step=f"Creating Scene {scene_num}")

            def on_encoding() -> None:
                self._update(job_id, step="Rendering Final Video")

            video_info = render_final_mp4(
                plan=plan,
                lipsync_envelope=lipsync_env,
                mixed_audio_wav=mixed_audio_wav,
                aspect_ratio=job["aspect_ratio"],
                out_mp4=out_mp4,
                on_scene_progress=on_scene,
                on_encoding_start=on_encoding,
            )
            video_info["voice_name"] = voice_name
            video_info["scene_count"] = len(plan["scenes"])

            # Clean up intermediate WAV/MP3 files so ephemeral disk stays lightweight
            for fname in os.listdir(work_dir):
                if fname.endswith((".wav", ".mp3")):
                    try:
                        os.remove(os.path.join(work_dir, fname))
                    except OSError:
                        pass

            self._update(
                job_id,
                status="completed",
                step="Video Ready",
                progress_pct=100,
                video_info=video_info,
                mp4_path=out_mp4,
            )
        except Exception as exc:
            self._update(job_id, status="failed", error=str(exc))


job_manager = JobManager()
