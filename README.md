# AI ANIMATION STUDIO

**Tagline:** *"Create Professional 2D Animated Videos with Just One Prompt!"*

A complete, free, open-source 2D Animation Video Generator built with **FastAPI**, **Pillow**, **Edge-TTS**, and **FFmpeg** (`imageio-ffmpeg`), featuring Google Sites iframe embedding support.

## Core Capabilities

- **Strictly 20 Seconds / 4 Continuous Scenes:** Every generated video has 4 continuous 5-second scenes (`0–5s`, `5–10s`, `10–15s`, `15–20s`) with automatic duration validation.
- **Only Hindi & English Supported:** Natural Hindi (`hi-IN-MadhurNeural` / `hi-IN-SwaraNeural`) and English (`en-IN-PrabhatNeural` / `en-IN-NeerjaNeural`) Male/Female voiceovers with 24 FPS lip-sync.
- **Consistent 2D Characters & Animation:** Characters retain identical design, colors, clothing, and pose continuity from Scene 1 through Scene 4, with procedural walking, flying, talking, jumping, blinking, and prop interactions.
- **Royalty-Free Music & SFX:** Procedural multi-chord background music + scene-matched sound effects mixed clearly below the voiceover.
- **Export Formats:** `16:9` (`1920×1080`) and `9:16` (`1080×1920`) watermark-free MP4 (`H.264 + AAC`).
- **Google Sites Compatible:** Sends `Content-Security-Policy: frame-ancestors 'self' https://sites.google.com https://*.sites.google.com https://*.googleusercontent.com https://*.google.com;` and omits blocking `X-Frame-Options` headers.

## Local Installation & Running

```bash
pip install -r requirements.txt
uvicorn backend.app:app --host 127.0.0.1 --port 8080
```

Open `http://127.0.0.1:8080/` in your browser.

### Optional Local Open-Source LLM (Ollama)

If deploying on a machine with 8+ GB RAM, set:

```bash
set OLLAMA_URL=http://127.0.0.1:11434
set OLLAMA_MODEL=llama3.2
```

When unset, the built-in bilingual continuity story planner runs with zero external API keys on low-RAM CPUs.

## Hardware, Hosting & Licensing Notes

- **Local CPU / RAM (Tested on ~4 GB RAM, Intel G41 integrated graphics):** Local diffusion models (Stable Diffusion / AnimateDiff / 7B+ LLMs) require 8–24 GB VRAM and cannot run on 4 GB RAM CPU-only hardware. This app uses a lightweight procedural 2D vector-rig animation engine (`Pillow` + `FFmpeg`) so it renders real 20s `1920×1080` MP4s reliably on 4 GB RAM without paid APIs.
- **Storage:** Each 20-second `1920×1080` MP4 uses ~1–3 MB inside `outputs/<job_id>/`.
- **Free Cloud Hosting Limits:** Free tiers (such as Render Free with 512 MB RAM or Hugging Face Spaces CPU Basic) may enforce memory/timeout limits on `1920×1080` rendering; Hugging Face Spaces (2 vCPU, 16 GB RAM Free tier) via the included `Dockerfile` is recommended for completely free public HTTPS hosting.
- **Model & Tool Licenses:** FastAPI (MIT), Uvicorn (BSD-3), Pillow (HPND), imageio-ffmpeg (BSD-2 + FFmpeg LGPL/GPL binary), Edge-TTS (LGPL-3.0 client using Microsoft Edge online TTS service—suitable for prototyping/personal use; for strict offline commercial TTS, swap `voice_engine.py` to Piper TTS / Coqui TTS).

## Google Sites Integration Steps

1. Deploy this repository (using `Dockerfile` on Hugging Face Spaces, Render, or Railway) to get a public **HTTPS** URL.
2. Open **https://sites.google.com/** and open your Google Sites project.
3. Click **Insert** -> **Embed** -> **By URL**.
4. Paste your deployed public **HTTPS** URL for AI Animation Studio.
5. Click **Insert** and resize the embedded frame across the page width/height.
6. Click **Publish** and test prompt entry, Hindi/English selection, generation, preview, and MP4 download inside the published site.
