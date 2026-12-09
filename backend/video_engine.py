"""FFmpeg video encoder and strict 20.00-second MP4 quality validator."""

from __future__ import annotations

import gc
import os
import re
import subprocess
from typing import Any, Callable, Dict, List, Tuple

import imageio_ffmpeg

from backend.animator_2d import FPS, render_animation_frames

ASPECT_RESOLUTIONS: Dict[str, Tuple[int, int]] = {
    "16:9": (1920, 1080),
    "9:16": (1080, 1920),
}

# Render canvas size in Python
RENDER_CANVAS: Dict[str, Tuple[int, int]] = {
    "16:9": (1280, 720),
    "9:16": (720, 1280),
}

# Memory-safe resolution for 512 MB RAM cloud free tiers (Render Free)
LOW_MEM_CANVAS: Dict[str, Tuple[int, int]] = {
    "16:9": (854, 480),
    "9:16": (480, 854),
}


class VideoRenderError(RuntimeError):
    """Raised when FFmpeg encoding or strict duration validation fails."""


def _ffmpeg_exe() -> str:
    return imageio_ffmpeg.get_ffmpeg_exe()


def inspect_mp4(mp4_path: str) -> Dict[str, Any]:
    if not os.path.exists(mp4_path) or os.path.getsize(mp4_path) < 4096:
        raise VideoRenderError("Rendered MP4 file is missing or unexpectedly small.")

    proc = subprocess.run(
        [_ffmpeg_exe(), "-i", mp4_path],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="ignore",
    )
    stderr = proc.stderr or ""
    dur_match = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", stderr)
    if not dur_match:
        raise VideoRenderError("Could not validate duration of rendered MP4.")

    hours, mins, secs = int(dur_match.group(1)), int(dur_match.group(2)), float(dur_match.group(3))
    duration = round(hours * 3600.0 + mins * 60.0 + secs, 2)

    has_video = "Video:" in stderr
    has_audio = "Audio:" in stderr
    if not has_video or not has_audio:
        raise VideoRenderError("Rendered MP4 is missing required video or audio stream.")

    if abs(duration - 20.0) > 0.25:
        raise VideoRenderError(
            f"Duration validation failed: expected 20.00s (4 x 5s scenes), got {duration:.2f}s."
        )

    return {
        "duration_seconds": duration,
        "has_video": has_video,
        "has_audio": has_audio,
        "file_size_bytes": os.path.getsize(mp4_path),
    }


def render_final_mp4(
    plan: Dict[str, Any],
    lipsync_envelope: List[float],
    mixed_audio_wav: str,
    aspect_ratio: str,
    out_mp4: str,
    on_scene_progress: Callable[[int], None] | None = None,
    on_encoding_start: Callable[[], None] | None = None,
) -> Dict[str, Any]:
    ratio = aspect_ratio if aspect_ratio in ASPECT_RESOLUTIONS else "16:9"
    low_mem = os.environ.get("LOW_MEMORY_MODE", "") == "1" or os.environ.get("RENDER", "") == "true"
    if low_mem:
        ren_w, ren_h = LOW_MEM_CANVAS[ratio]
        out_w, out_h = ren_w, ren_h
    else:
        ren_w, ren_h = RENDER_CANVAS[ratio]
        out_w, out_h = ASPECT_RESOLUTIONS[ratio]
    os.makedirs(os.path.dirname(out_mp4), exist_ok=True)
    gc.collect()

    cmd = [
        _ffmpeg_exe(),
        "-y",
        "-f",
        "rawvideo",
        "-vcodec",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{ren_w}x{ren_h}",
        "-r",
        str(FPS),
        "-i",
        "pipe:0",
        "-i",
        mixed_audio_wav,
    ]
    if (out_w, out_h) != (ren_w, ren_h):
        cmd.extend(["-vf", f"scale={out_w}:{out_h}:flags=bicubic"])
    if low_mem:
        # Disable lookahead/bframe buffers so x264 stays well within 512 MB RAM containers
        cmd.extend(["-threads", "1", "-x264-params", "rc-lookahead=8:ref=1:bframes=0:sync-lookahead=0"])

    cmd.extend(
        [
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-crf",
            "23" if low_mem else "21",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "128k" if low_mem else "192k",
            "-ar",
            "44100",
            "-t",
            "20.000",
            "-movflags",
            "+faststart",
            out_mp4,
        ]
    )

    proc = subprocess.Popen(
        cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    assert proc.stdin is not None

    try:
        render_animation_frames(
            plan=plan,
            lipsync_envelope=lipsync_envelope,
            width=ren_w,
            height=ren_h,
            on_frame_bytes=proc.stdin.write,
            on_scene_progress=on_scene_progress,
        )
        if on_encoding_start:
            on_encoding_start()
        try:
            if proc.stdin and not proc.stdin.closed:
                proc.stdin.flush()
                proc.stdin.close()
        except (BrokenPipeError, OSError, ValueError):
            pass
        # Prevent Python 3.12 subprocess.communicate() from flushing an already-closed stdin
        proc.stdin = None
        _, stderr_bytes = proc.communicate(timeout=180)
    except Exception as exc:
        err_tail = ""
        try:
            proc.kill()
            _, stderr_bytes = proc.communicate(timeout=5)
            err_tail = (stderr_bytes or b"").decode("utf-8", errors="ignore")[-300:]
        except Exception:
            pass
        raise VideoRenderError(f"Video rendering interrupted: {exc} {err_tail}".strip()) from exc

    if proc.returncode != 0:
        err_tail = (stderr_bytes or b"").decode("utf-8", errors="ignore")[-400:]
        raise VideoRenderError(f"FFmpeg failed with exit code {proc.returncode}: {err_tail}")

    validation = inspect_mp4(out_mp4)
    return {
        "resolution": f"{out_w}x{out_h}",
        "aspect_ratio": ratio,
        "fps": FPS,
        **validation,
    }
