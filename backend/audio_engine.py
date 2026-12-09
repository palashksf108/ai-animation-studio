"""Procedural royalty-free background music, scene sound effects, and voice-dominant mixing."""

from __future__ import annotations

import math
import os
import struct
import subprocess
import wave
from typing import Dict, List

import imageio_ffmpeg

SAMPLE_RATE = 44100
TOTAL_DURATION = 20.0
TOTAL_SAMPLES = int(SAMPLE_RATE * TOTAL_DURATION)


def _ffmpeg_exe() -> str:
    return imageio_ffmpeg.get_ffmpeg_exe()


def _write_mono_wav(path: str, samples: List[float]) -> None:
    with wave.open(path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        clipped = bytearray()
        for val in samples:
            v = max(-0.98, min(0.98, val))
            clipped.extend(struct.pack("<h", int(v * 32767.0)))
        wf.writeframes(bytes(clipped))


def _synthesize_bgm(scenes: List[Dict], out_wav: str) -> None:
    """Synthesize a gentle 20s acoustic-style royalty-free melody adapted to scene moods."""
    # C major / F major / G major warm progression across 4 scenes (5s each)
    chords = [
        (261.63, 329.63, 392.00),  # Scene 1: C major (calm opening)
        (220.00, 261.63, 329.63),  # Scene 2: A minor (curious / thirsty)
        (174.61, 220.00, 261.63),  # Scene 3: F major (clever / hopeful)
        (196.00, 246.94, 293.66),  # Scene 4: G -> warm bright finish
    ]
    melody_notes = [
        [523.25, 587.33, 659.25, 587.33, 523.25, 659.25, 783.99, 659.25],
        [440.00, 523.25, 587.33, 523.25, 440.00, 493.88, 523.25, 440.00],
        [349.23, 440.00, 523.25, 587.33, 659.25, 587.33, 523.25, 440.00],
        [523.25, 659.25, 783.99, 659.25, 783.99, 880.00, 783.99, 1046.50],
    ]

    samples = [0.0] * TOTAL_SAMPLES
    two_pi = 2.0 * math.pi

    for idx in range(TOTAL_SAMPLES):
        t = idx / SAMPLE_RATE
        scene_idx = min(3, int(t // 5.0))
        local_t = t - scene_idx * 5.0

        chord = chords[scene_idx]
        pad = (
            0.35 * math.sin(two_pi * chord[0] * t)
            + 0.25 * math.sin(two_pi * chord[1] * t)
            + 0.20 * math.sin(two_pi * chord[2] * t)
        )

        # Gentle plucked marimba-like note every 0.625s
        note_pos = local_t / 0.625
        note_idx = min(7, int(note_pos))
        note_t = (note_pos - note_idx) * 0.625
        note_freq = melody_notes[scene_idx][note_idx]
        pluck_env = math.exp(-5.5 * note_t) * min(1.0, note_t / 0.015)
        melody = 0.40 * pluck_env * (
            math.sin(two_pi * note_freq * t) + 0.25 * math.sin(two_pi * note_freq * 2.0 * t)
        )

        # Global fade in (0.5s) and fade out (0.8s)
        env = 1.0
        if t < 0.5:
            env = t / 0.5
        elif t > TOTAL_DURATION - 0.8:
            env = max(0.0, (TOTAL_DURATION - t) / 0.8)

        samples[idx] = (pad * 0.35 + melody * 0.65) * env * 0.45

    _write_mono_wav(out_wav, samples)


def _add_tone_burst(
    samples: List[float],
    start_sec: float,
    dur_sec: float,
    freq_start: float,
    freq_end: float,
    amp: float,
) -> None:
    start_i = max(0, int(start_sec * SAMPLE_RATE))
    count = int(dur_sec * SAMPLE_RATE)
    two_pi = 2.0 * math.pi
    phase = 0.0
    for k in range(count):
        pos = start_i + k
        if pos >= len(samples):
            break
        frac = k / max(1, count)
        freq = freq_start + (freq_end - freq_start) * frac
        phase += two_pi * freq / SAMPLE_RATE
        env = math.sin(math.pi * frac) * math.exp(-2.5 * frac)
        samples[pos] += math.sin(phase) * env * amp


def _synthesize_sfx(scenes: List[Dict], out_wav: str) -> None:
    """Synthesize subtle scene-appropriate sound effects (footsteps, bird chirp, water splash, chime)."""
    samples = [0.0] * TOTAL_SAMPLES

    for scene in scenes:
        s_start = float(scene["start_sec"])
        sfx_type = scene.get("sfx", "footsteps")

        if sfx_type == "footsteps":
            for step in range(6):
                _add_tone_burst(samples, s_start + 0.35 + step * 0.72, 0.09, 130.0, 65.0, 0.28)
        elif sfx_type == "crow_chirp":
            for chirp_t in (0.6, 1.05, 2.8):
                _add_tone_burst(samples, s_start + chirp_t, 0.14, 980.0, 1480.0, 0.22)
        elif sfx_type == "water_splash":
            for drop_t in (1.1, 1.9, 2.7, 3.4):
                _add_tone_burst(samples, s_start + drop_t, 0.16, 420.0, 1280.0, 0.24)
        elif sfx_type == "sparkle":
            for idx_note, freq in enumerate((660.0, 880.0, 1174.66)):
                _add_tone_burst(samples, s_start + 0.9 + idx_note * 0.22, 0.24, freq, freq * 1.06, 0.22)
        elif sfx_type == "celebrate_chime":
            for idx_note, freq in enumerate((523.25, 659.25, 783.99, 1046.50)):
                _add_tone_burst(samples, s_start + 2.4 + idx_note * 0.18, 0.42, freq, freq, 0.25)

        # Gentle transition chime between scenes
        if s_start > 0.0:
            _add_tone_burst(samples, s_start + 0.02, 0.22, 587.33, 880.0, 0.12)

    _write_mono_wav(out_wav, samples)


def mix_soundtrack(voice_wav: str, scenes: List[Dict], work_dir: str) -> str:
    """Create BGM + SFX and mix with clear, voice-dominant audio into 20.000s stereo WAV."""
    bgm_wav = os.path.join(work_dir, "bgm_20s.wav")
    sfx_wav = os.path.join(work_dir, "sfx_20s.wav")
    final_audio_wav = os.path.join(work_dir, "final_mix_20s.wav")

    _synthesize_bgm(scenes, bgm_wav)
    _synthesize_sfx(scenes, sfx_wav)

    # Voiceover clearly louder (1.45) than SFX (0.35) and BGM (0.18)
    filter_complex = (
        "[0:a]volume=1.45,aresample=44100[v];"
        "[1:a]volume=0.18,aresample=44100[b];"
        "[2:a]volume=0.32,aresample=44100[s];"
        "[v][b][s]amix=inputs=3:duration=first:dropout_transition=0:normalize=0,"
        "alimiter=limit=0.92,aformat=channel_layouts=stereo[outa]"
    )

    cmd = [
        _ffmpeg_exe(),
        "-y",
        "-i",
        voice_wav,
        "-i",
        bgm_wav,
        "-i",
        sfx_wav,
        "-filter_complex",
        filter_complex,
        "-map",
        "[outa]",
        "-t",
        f"{TOTAL_DURATION:.3f}",
        "-ar",
        str(SAMPLE_RATE),
        "-c:a",
        "pcm_s16le",
        final_audio_wav,
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore")
    if res.returncode != 0 or not os.path.exists(final_audio_wav):
        raise RuntimeError(f"Audio mixing failed: {res.stderr[-300:]}")
    return final_audio_wav
