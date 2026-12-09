"""Automatic Hindi & English voiceover generation and 24 FPS lip-sync envelope extractor.

Uses free Microsoft Edge Neural TTS (`edge-tts`) with Male/Female voice options
for Hindi and English, and fits every scene's voiceover strictly inside its
5.000-second window using FFmpeg so the combined 4-scene narration is 20.000s.
"""

from __future__ import annotations

import asyncio
import math
import os
import re
import struct
import subprocess
import wave
from typing import Dict, List, Tuple

import edge_tts
import imageio_ffmpeg

SAMPLE_RATE = 44100
FPS = 24
SCENE_DURATION = 5.0
TOTAL_FRAMES = 480

VOICE_MAP: Dict[Tuple[str, str], str] = {
    ("hi", "male"): "hi-IN-MadhurNeural",
    ("hi", "female"): "hi-IN-SwaraNeural",
    ("en", "male"): "en-IN-PrabhatNeural",
    ("en", "female"): "en-IN-NeerjaNeural",
}


class VoiceGenerationError(RuntimeError):
    """Raised when voiceover synthesis fails."""


def _ffmpeg_exe() -> str:
    return imageio_ffmpeg.get_ffmpeg_exe()


def _probe_duration_seconds(audio_path: str) -> float:
    proc = subprocess.run(
        [_ffmpeg_exe(), "-i", audio_path],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="ignore",
    )
    match = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", proc.stderr or "")
    if not match:
        return 0.0
    hours, mins, secs = int(match.group(1)), int(match.group(2)), float(match.group(3))
    return hours * 3600.0 + mins * 60.0 + secs


async def _synthesize_edge_tts(text: str, voice: str, out_mp3: str) -> None:
    communicate = edge_tts.Communicate(text=text, voice=voice)
    await communicate.save(out_mp3)


def _run_coro(coro) -> None:
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None
    if loop and loop.is_running():
        new_loop = asyncio.new_event_loop()
        try:
            new_loop.run_until_complete(coro)
        finally:
            new_loop.close()
    else:
        asyncio.run(coro)


def _fit_to_scene_slot(raw_audio: str, out_wav: str, slot_sec: float = SCENE_DURATION) -> None:
    dur = _probe_duration_seconds(raw_audio)
    filters: List[str] = []
    # Slight lead-in silence (0.2s) and keep narration inside 4.7s so it never clips
    if dur > 4.55:
        tempo = min(1.5, dur / 4.45)
        filters.append(f"atempo={tempo:.4f}")
    filters.append("adelay=200|200")
    filters.append(f"apad=whole_dur={slot_sec:.3f}")

    cmd = [
        _ffmpeg_exe(),
        "-y",
        "-i",
        raw_audio,
        "-af",
        ",".join(filters),
        "-t",
        f"{slot_sec:.3f}",
        "-ar",
        str(SAMPLE_RATE),
        "-ac",
        "1",
        "-c:a",
        "pcm_s16le",
        out_wav,
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore")
    if res.returncode != 0 or not os.path.exists(out_wav):
        raise VoiceGenerationError(f"FFmpeg audio timing failed: {res.stderr[-300:]}")


def _concat_wavs(wav_paths: List[str], out_wav: str) -> None:
    with wave.open(out_wav, "wb") as out_w:
        out_w.setnchannels(1)
        out_w.setsampwidth(2)
        out_w.setframerate(SAMPLE_RATE)
        for path in wav_paths:
            with wave.open(path, "rb") as in_w:
                out_w.writeframes(in_w.readframes(in_w.getnframes()))


def _extract_lipsync_envelope(wav_path: str, total_frames: int = TOTAL_FRAMES) -> List[float]:
    with wave.open(wav_path, "rb") as wf:
        raw = wf.readframes(wf.getnframes())

    total_samples = len(raw) // 2
    if total_samples == 0:
        return [0.0] * total_frames

    samples = struct.unpack(f"<{total_samples}h", raw)
    samples_per_frame = max(1, total_samples // total_frames)

    raw_env: List[float] = []
    for frame_idx in range(total_frames):
        start = frame_idx * samples_per_frame
        end = min(total_samples, start + samples_per_frame)
        if start >= end:
            raw_env.append(0.0)
            continue
        sq_sum = 0.0
        for s in samples[start:end]:
            sq_sum += float(s * s)
        rms = math.sqrt(sq_sum / (end - start)) / 32768.0
        raw_env.append(rms)

    peak = max(raw_env) if raw_env else 1.0
    if peak < 1e-4:
        return [0.0] * total_frames

    normalized = [min(1.0, max(0.0, (v / peak) * 1.35)) for v in raw_env]
    # Light smoothing so mouth movement looks natural rather than jittery
    smoothed: List[float] = []
    for i in range(len(normalized)):
        prev_v = normalized[i - 1] if i > 0 else normalized[i]
        next_v = normalized[i + 1] if i + 1 < len(normalized) else normalized[i]
        val = (prev_v + 2.0 * normalized[i] + next_v) / 4.0
        smoothed.append(0.0 if val < 0.06 else round(val, 3))
    return smoothed


def generate_voiceover(
    scenes: List[Dict],
    language: str,
    voice_gender: str,
    work_dir: str,
) -> Tuple[str, List[float], str]:
    """Generate 4 continuous 5-second Hindi/English voiceover tracks + combined 20s WAV."""
    gender = voice_gender if voice_gender in ("male", "female") else "male"
    voice_name = VOICE_MAP.get((language, gender))
    if not voice_name:
        raise VoiceGenerationError(f"Unsupported language/voice combination: {language}/{gender}")

    os.makedirs(work_dir, exist_ok=True)
    scene_wavs: List[str] = []

    for scene in scenes:
        idx = int(scene["scene_number"])
        narration = (scene.get("narration") or "").strip()
        if not narration:
            raise VoiceGenerationError(f"Missing narration text for Scene {idx}")

        raw_mp3 = os.path.join(work_dir, f"voice_scene_{idx}.mp3")
        fitted_wav = os.path.join(work_dir, f"voice_scene_{idx}.wav")

        try:
            _run_coro(_synthesize_edge_tts(narration, voice_name, raw_mp3))
        except Exception as exc:
            raise VoiceGenerationError(
                f"Edge-TTS voice generation failed for Scene {idx} ({voice_name}): {exc}"
            ) from exc

        if not os.path.exists(raw_mp3) or os.path.getsize(raw_mp3) < 256:
            raise VoiceGenerationError(f"Generated voice audio for Scene {idx} is empty.")

        _fit_to_scene_slot(raw_mp3, fitted_wav, SCENE_DURATION)
        scene_wavs.append(fitted_wav)

    full_voice_wav = os.path.join(work_dir, "voice_full_20s.wav")
    _concat_wavs(scene_wavs, full_voice_wav)
    envelope = _extract_lipsync_envelope(full_voice_wav, TOTAL_FRAMES)
    return full_voice_wav, envelope, voice_name
