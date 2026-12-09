"""Automatic prompt enhancement and 4-scene continuous story planner.

Supports ONLY Hindi ('hi') and English ('en').
Optionally connects to a local open-source Ollama server (via OLLAMA_URL / OLLAMA_MODEL)
when deployed on hardware with sufficient RAM/GPU, and includes a built-in deterministic
bilingual story & continuity engine that runs on low-RAM CPU machines without paid APIs.
"""

from __future__ import annotations

import json
import os
import re
import urllib.request
from typing import Any, Dict, List

SUPPORTED_LANGUAGES = {"hi", "en"}
SCENE_COUNT = 4
SCENE_DURATION_SECONDS = 5.0
TOTAL_DURATION_SECONDS = 20.0

CHARACTER_ARCHETYPES: Dict[str, Dict[str, Any]] = {
    "fox": {
        "species": "fox",
        "name_en": "Foxy",
        "name_hi": "चतुर लोमड़ी",
        "primary_color": "#E46B2D",
        "secondary_color": "#FFF2DC",
        "accent_color": "#2C2420",
        "clothing_color": "#2B6CB0",
        "accessory": "blue_scarf",
        "scale": 1.0,
    },
    "crow": {
        "species": "crow",
        "name_en": "Kaku Crow",
        "name_hi": "प्यासा कौवा",
        "primary_color": "#262B38",
        "secondary_color": "#454D61",
        "accent_color": "#F5A623",
        "clothing_color": "#D97706",
        "accessory": "none",
        "scale": 0.85,
    },
    "rabbit": {
        "species": "rabbit",
        "name_en": "Bunny",
        "name_hi": "नन्हा खरगोश",
        "primary_color": "#F3F4F6",
        "secondary_color": "#FBCFE8",
        "accent_color": "#EC4899",
        "clothing_color": "#10B981",
        "accessory": "green_vest",
        "scale": 0.9,
    },
    "tortoise": {
        "species": "tortoise",
        "name_en": "Toto",
        "name_hi": "धीरा कछुआ",
        "primary_color": "#4D7C0F",
        "secondary_color": "#A3E635",
        "accent_color": "#713F12",
        "clothing_color": "#CA8A04",
        "accessory": "shell",
        "scale": 0.85,
    },
    "lion": {
        "species": "lion",
        "name_en": "Shera",
        "name_hi": "वीर शेर",
        "primary_color": "#F59E0B",
        "secondary_color": "#FEF3C7",
        "accent_color": "#92400E",
        "clothing_color": "#B91C1C",
        "accessory": "mane",
        "scale": 1.12,
    },
    "robot": {
        "species": "robot",
        "name_en": "Robo",
        "name_hi": "रोबो मित्र",
        "primary_color": "#60A5FA",
        "secondary_color": "#DBEAFE",
        "accent_color": "#7C3AED",
        "clothing_color": "#1E3A8A",
        "accessory": "antenna",
        "scale": 1.0,
    },
    "boy": {
        "species": "human_boy",
        "name_en": "Aarav",
        "name_hi": "आरव",
        "primary_color": "#F2B88B",
        "secondary_color": "#1F2937",
        "accent_color": "#2563EB",
        "clothing_color": "#3B82F6",
        "accessory": "backpack",
        "scale": 1.0,
    },
    "girl": {
        "species": "human_girl",
        "name_en": "Ananya",
        "name_hi": "अनन्या",
        "primary_color": "#F5C29B",
        "secondary_color": "#27272A",
        "accent_color": "#DB2777",
        "clothing_color": "#EC4899",
        "accessory": "ribbon",
        "scale": 1.0,
    },
    "dog": {
        "species": "dog",
        "name_en": "Bruno",
        "name_hi": "ब्रूनो",
        "primary_color": "#C68B59",
        "secondary_color": "#FDE68A",
        "accent_color": "#EF4444",
        "clothing_color": "#EF4444",
        "accessory": "red_collar",
        "scale": 0.95,
    },
    "cat": {
        "species": "cat",
        "name_en": "Mimi",
        "name_hi": "मिमी बिल्ली",
        "primary_color": "#FB923C",
        "secondary_color": "#FFF7ED",
        "accent_color": "#F43F5E",
        "clothing_color": "#8B5CF6",
        "accessory": "bell_collar",
        "scale": 0.88,
    },
    "bird": {
        "species": "crow",
        "name_en": "Chirpy",
        "name_hi": "नन्ही चिड़िया",
        "primary_color": "#38BDF8",
        "secondary_color": "#E0F2FE",
        "accent_color": "#F59E0B",
        "clothing_color": "#0284C7",
        "accessory": "none",
        "scale": 0.78,
    },
}

KEYWORD_TO_ARCHETYPE = [
    (r"\b(fox|lomdi|lomadi)\b|लोमड़ी", "fox"),
    (r"\b(crow|kauwa|kaua|raven)\b|कौवा|कौआ", "crow"),
    (r"\b(rabbit|hare|bunny|khargosh)\b|खरगोश", "rabbit"),
    (r"\b(tortoise|turtle|kachhua)\b|कछुआ", "tortoise"),
    (r"\b(lion|tiger|sher)\b|शेर", "lion"),
    (r"\b(robot|ai|bot|machine)\b|रोबोट", "robot"),
    (r"\b(girl|sister|princess|beti|ladki|ananya)\b|लड़की|बेटी|बहन", "girl"),
    (r"\b(boy|kid|child|farmer|student|man|ladka|aarav|raju)\b|लड़का|बच्चा|किसान", "boy"),
    (r"\b(dog|puppy|kutta)\b|कुत्ता", "dog"),
    (r"\b(cat|kitten|billi)\b|बिल्ली", "cat"),
    (r"\b(bird|sparrow|parrot|chidiya)\b|चिड़िया|पक्षी", "bird"),
]

ENVIRONMENT_KEYWORDS = [
    (r"\b(forest|jungle|woods|tree|jungle)\b|जंगल|वन", "forest"),
    (r"\b(village|farm|khet|gaon)\b|गाँव|गांव|खेत", "village"),
    (r"\b(city|town|street|road|market|urban)\b|शहर|सड़क", "city"),
    (r"\b(house|home|room|kitchen|ghar)\b|घर", "house"),
    (r"\b(river|lake|pond|water|ocean|nadi)\b|नदी|तालाब|पानी", "river"),
    (r"\b(space|moon|planet|stars|rocket)\b|अंतरिक्ष|चाँद", "space"),
]


def _detect_environment(prompt: str) -> str:
    lower = prompt.lower()
    for pattern, env in ENVIRONMENT_KEYWORDS:
        if re.search(pattern, lower):
            return env
    return "forest"


def _detect_characters(prompt: str) -> List[Dict[str, Any]]:
    lower = prompt.lower()
    found_keys: List[str] = []
    for pattern, key in KEYWORD_TO_ARCHETYPE:
        if re.search(pattern, lower) and key not in found_keys:
            found_keys.append(key)
        if len(found_keys) == 2:
            break

    if not found_keys:
        found_keys = ["boy", "rabbit"]
    elif len(found_keys) == 1:
        primary = found_keys[0]
        companion = "girl" if primary == "boy" else ("bird" if primary not in ("crow", "bird") else "fox")
        found_keys.append(companion)

    characters: List[Dict[str, Any]] = []
    for idx, key in enumerate(found_keys):
        base = dict(CHARACTER_ARCHETYPES[key])
        base["id"] = f"char_{idx + 1}"
        characters.append(base)
    return characters


def _detect_props(prompt: str, environment: str) -> List[str]:
    lower = prompt.lower()
    props: List[str] = []
    if re.search(r"\b(thirsty|water|pot|pitcher|pyasa|pani)\b|प्यासा|पानी|मटका|घड़ा", lower):
        props.extend(["tree", "water_pot", "pebbles"])
    elif environment == "forest":
        props.extend(["tree", "flowers", "bush"])
    elif environment == "village":
        props.extend(["cottage", "tree", "well"])
    elif environment == "city":
        props.extend(["buildings", "streetlamp", "bench"])
    elif environment == "river":
        props.extend(["river", "tree", "stones"])
    else:
        props.extend(["tree", "bench", "flowers"])
    return props


def _build_fox_crow_story(language: str, characters: List[Dict[str, Any]], environment: str) -> Dict[str, Any]:
    fox_id = characters[0]["id"]
    crow_id = characters[1]["id"]

    if language == "hi":
        title = "चतुर लोमड़ी और प्यासा कौवा"
        enhanced_concept = (
            "हरे-भरे सुंदर जंगल में एक चतुर लोमड़ी की मुलाकात एक प्यासे कौवे से होती है। "
            "दोनों मिलकर मटके में कंकड़ डालकर पानी ऊपर लाते हैं और सच्ची मित्रता का उदाहरण देते हैं।"
        )
        narrations = [
            "सुबह के सुंदर जंगल में एक चतुर लोमड़ी टहलती हुई आगे बढ़ रही थी।",
            "तभी पेड़ की डाल पर उसे एक प्यासा कौवा और सूखा मटका दिखाई दिया।",
            "लोमड़ी मुस्कुराई और बोली, आओ हम दोनों मिलकर मटके में कंकड़ डालते हैं।",
            "पानी ऊपर आ गया, कौवे ने प्यास बुझाई और दोनों पक्के दोस्त बन गए।",
        ]
        scene_titles = [
            "दृश्य 1: जंगल में लोमड़ी की सैर",
            "दृश्य 2: प्यासे कौवे से मुलाकात",
            "दृश्य 3: मटके और कंकड़ का उपाय",
            "दृश्य 4: खुशहाल अंत और दोस्ती",
        ]
    else:
        title = "The Clever Fox and the Thirsty Crow"
        enhanced_concept = (
            "In a sunlit green forest, a clever fox meets a thirsty crow beside a half-empty water pot. "
            "Working together with smart teamwork, they raise the water level and celebrate a heartwarming friendship."
        )
        narrations = [
            "On a bright morning, a clever fox walked happily through the peaceful forest.",
            "Soon, the fox spotted a thirsty crow resting near an old water pot.",
            "Let us drop pebbles into the pot together, the clever fox suggested kindly.",
            "The water rose to the top, the crow drank happily, and both cheered together.",
        ]
        scene_titles = [
            "Scene 1: Fox Walks in the Forest",
            "Scene 2: Meeting the Thirsty Crow",
            "Scene 3: Teamwork by the Water Pot",
            "Scene 4: A Happy Refreshing Ending",
        ]

    # Exact continuous pose handoff across Scenes 1 -> 2 -> 3 -> 4
    s1_start = {
        fox_id: {"x": 0.14, "y": 0.74, "facing": "right", "action": "walk", "expression": "curious"},
        crow_id: {"x": 0.74, "y": 0.34, "facing": "left", "action": "sit", "expression": "sad"},
    }
    s1_end = {
        fox_id: {"x": 0.36, "y": 0.74, "facing": "right", "action": "walk", "expression": "curious"},
        crow_id: {"x": 0.74, "y": 0.34, "facing": "left", "action": "sit", "expression": "sad"},
    }
    s2_end = {
        fox_id: {"x": 0.44, "y": 0.74, "facing": "right", "action": "talk", "expression": "surprised"},
        crow_id: {"x": 0.67, "y": 0.68, "facing": "left", "action": "fly", "expression": "sad"},
    }
    s3_end = {
        fox_id: {"x": 0.47, "y": 0.74, "facing": "right", "action": "talk", "expression": "happy"},
        crow_id: {"x": 0.65, "y": 0.69, "facing": "left", "action": "interact", "expression": "curious"},
    }
    s4_end = {
        fox_id: {"x": 0.45, "y": 0.74, "facing": "right", "action": "celebrate", "expression": "happy"},
        crow_id: {"x": 0.63, "y": 0.62, "facing": "left", "action": "jump", "expression": "happy"},
    }

    scenes = [
        {
            "scene_number": 1,
            "start_sec": 0.0,
            "end_sec": 5.0,
            "title": scene_titles[0],
            "narration": narrations[0],
            "speaker_id": fox_id,
            "mood": "calm",
            "sfx": "footsteps",
            "water_level": 0.25,
            "pebbles_count": 0,
            "camera": {"zoom_start": 1.0, "zoom_end": 1.04, "pan_x_start": -0.02, "pan_x_end": 0.0},
            "lighting": "morning_gold",
            "start_state": s1_start,
            "end_state": s1_end,
            "visual_description": f"{environment} path with swaying trees, sunlight rays, fox walking from left while crow rests on branch.",
        },
        {
            "scene_number": 2,
            "start_sec": 5.0,
            "end_sec": 10.0,
            "title": scene_titles[1],
            "narration": narrations[1],
            "speaker_id": crow_id,
            "mood": "curious",
            "sfx": "crow_chirp",
            "water_level": 0.25,
            "pebbles_count": 0,
            "camera": {"zoom_start": 1.04, "zoom_end": 1.08, "pan_x_start": 0.0, "pan_x_end": 0.02},
            "lighting": "morning_gold",
            "start_state": s1_end,
            "end_state": s2_end,
            "visual_description": "Fox stops near the tree and spots the thirsty crow fluttering down toward the earthen water pot.",
        },
        {
            "scene_number": 3,
            "start_sec": 10.0,
            "end_sec": 15.0,
            "title": scene_titles[2],
            "narration": narrations[2],
            "speaker_id": fox_id,
            "mood": "clever",
            "sfx": "water_splash",
            "water_level": 0.78,
            "pebbles_count": 4,
            "camera": {"zoom_start": 1.08, "zoom_end": 1.12, "pan_x_start": 0.02, "pan_x_end": 0.02},
            "lighting": "bright_day",
            "start_state": s2_end,
            "end_state": s3_end,
            "visual_description": "Fox speaks with encouraging gestures as pebbles drop into the pot and cool water rises up.",
        },
        {
            "scene_number": 4,
            "start_sec": 15.0,
            "end_sec": 20.0,
            "title": scene_titles[3],
            "narration": narrations[3],
            "speaker_id": crow_id,
            "mood": "happy",
            "sfx": "celebrate_chime",
            "water_level": 0.92,
            "pebbles_count": 5,
            "camera": {"zoom_start": 1.12, "zoom_end": 1.0, "pan_x_start": 0.02, "pan_x_end": 0.0},
            "lighting": "warm_sunset",
            "start_state": s3_end,
            "end_state": s4_end,
            "visual_description": "The refreshed crow jumps with joy beside the smiling fox under warm golden light.",
        },
    ]

    return {
        "title": title,
        "enhanced_concept": enhanced_concept,
        "environment": environment,
        "props": ["tree", "water_pot", "pebbles"],
        "characters": characters,
        "scenes": scenes,
    }


def _build_general_continuous_story(
    prompt: str, language: str, characters: List[Dict[str, Any]], environment: str, props: List[str]
) -> Dict[str, Any]:
    c1 = characters[0]
    c2 = characters[1]
    c1_id = c1["id"]
    c2_id = c2["id"]
    clean_prompt = re.sub(r"\s+", " ", prompt).strip().rstrip(".")

    if language == "hi":
        n1 = c1["name_hi"]
        n2 = c2["name_hi"]
        title = f"{n1} और {n2} की कहानी"
        enhanced_concept = (
            f"यह कहानी '{clean_prompt}' पर आधारित है, जहाँ {n1} और {n2} एक साथ "
            f"मुलाकात करते हैं, मिलकर समस्या का हल निकालते हैं और खुशहाल अंत तक पहुँचते हैं।"
        )
        narrations = [
            f"एक सुंदर सुबह {n1} मुस्कुराते हुए आगे बढ़ रहा था।",
            f"तभी रास्ते में उसकी मुलाकात अपने प्यारे साथी {n2} से हुई।",
            f"दोनों ने खुशी से बात की और मिलकर एक नया कदम उठाया।",
            f"सही सोच और दोस्ती से दोनों को सुंदर और सुखद सफलता मिली।",
        ]
        scene_titles = [
            "दृश्य 1: कहानी की शुरुआत",
            "दृश्य 2: नई मुलाकात",
            "दृश्य 3: मिलजुल कर प्रयास",
            "दृश्य 4: सुखद समापन",
        ]
    else:
        n1 = c1["name_en"]
        n2 = c2["name_en"]
        title = f"{n1} and {n2}: A Short Tale"
        enhanced_concept = (
            f"Inspired by '{clean_prompt}', {n1} and {n2} meet in a vibrant {environment}, "
            f"share ideas through teamwork, and reach a joyful ending."
        )
        narrations = [
            f"One bright morning, {n1} set out happily through the lively {environment}.",
            f"Along the way, {n1} met {n2} waiting near a quiet corner.",
            f"Let us work together as a team, {n1} said with a bright smile.",
            f"With kindness and clever teamwork, {n1} and {n2} celebrated a wonderful ending.",
        ]
        scene_titles = [
            f"Scene 1: {n1} Begins the Journey",
            f"Scene 2: Meeting {n2}",
            "Scene 3: Working Together",
            "Scene 4: A Joyful Ending",
        ]

    s1_start = {
        c1_id: {"x": 0.14, "y": 0.74, "facing": "right", "action": "walk", "expression": "happy"},
        c2_id: {"x": 0.76, "y": 0.74, "facing": "left", "action": "sit", "expression": "curious"},
    }
    s1_end = {
        c1_id: {"x": 0.36, "y": 0.74, "facing": "right", "action": "walk", "expression": "curious"},
        c2_id: {"x": 0.74, "y": 0.74, "facing": "left", "action": "sit", "expression": "curious"},
    }
    s2_end = {
        c1_id: {"x": 0.42, "y": 0.74, "facing": "right", "action": "talk", "expression": "surprised"},
        c2_id: {"x": 0.65, "y": 0.74, "facing": "left", "action": "walk", "expression": "curious"},
    }
    s3_end = {
        c1_id: {"x": 0.45, "y": 0.74, "facing": "right", "action": "talk", "expression": "happy"},
        c2_id: {"x": 0.62, "y": 0.74, "facing": "left", "action": "interact", "expression": "happy"},
    }
    s4_end = {
        c1_id: {"x": 0.44, "y": 0.74, "facing": "right", "action": "celebrate", "expression": "happy"},
        c2_id: {"x": 0.60, "y": 0.74, "facing": "left", "action": "jump", "expression": "happy"},
    }

    scenes = [
        {
            "scene_number": 1,
            "start_sec": 0.0,
            "end_sec": 5.0,
            "title": scene_titles[0],
            "narration": narrations[0],
            "speaker_id": c1_id,
            "mood": "calm",
            "sfx": "footsteps",
            "water_level": 0.0,
            "pebbles_count": 0,
            "camera": {"zoom_start": 1.0, "zoom_end": 1.04, "pan_x_start": -0.02, "pan_x_end": 0.0},
            "lighting": "morning_gold",
            "start_state": s1_start,
            "end_state": s1_end,
            "visual_description": f"{n1} walks gracefully through the {environment}.",
        },
        {
            "scene_number": 2,
            "start_sec": 5.0,
            "end_sec": 10.0,
            "title": scene_titles[1],
            "narration": narrations[1],
            "speaker_id": c2_id,
            "mood": "curious",
            "sfx": "crow_chirp",
            "water_level": 0.0,
            "pebbles_count": 0,
            "camera": {"zoom_start": 1.04, "zoom_end": 1.08, "pan_x_start": 0.0, "pan_x_end": 0.01},
            "lighting": "morning_gold",
            "start_state": s1_end,
            "end_state": s2_end,
            "visual_description": f"{n1} notices {n2} and approaches warmly.",
        },
        {
            "scene_number": 3,
            "start_sec": 10.0,
            "end_sec": 15.0,
            "title": scene_titles[2],
            "narration": narrations[2],
            "speaker_id": c1_id,
            "mood": "clever",
            "sfx": "sparkle",
            "water_level": 0.0,
            "pebbles_count": 0,
            "camera": {"zoom_start": 1.08, "zoom_end": 1.11, "pan_x_start": 0.01, "pan_x_end": 0.01},
            "lighting": "bright_day",
            "start_state": s2_end,
            "end_state": s3_end,
            "visual_description": f"{n1} and {n2} talk and collaborate harmoniously.",
        },
        {
            "scene_number": 4,
            "start_sec": 15.0,
            "end_sec": 20.0,
            "title": scene_titles[3],
            "narration": narrations[3],
            "speaker_id": c2_id,
            "mood": "happy",
            "sfx": "celebrate_chime",
            "water_level": 0.0,
            "pebbles_count": 0,
            "camera": {"zoom_start": 1.11, "zoom_end": 1.0, "pan_x_start": 0.01, "pan_x_end": 0.0},
            "lighting": "warm_sunset",
            "start_state": s3_end,
            "end_state": s4_end,
            "visual_description": f"{n1} and {n2} celebrate together in warm golden sunlight.",
        },
    ]

    return {
        "title": title,
        "enhanced_concept": enhanced_concept,
        "environment": environment,
        "props": props,
        "characters": characters,
        "scenes": scenes,
    }


def _try_ollama_enhance(prompt: str, language: str, fallback_plan: Dict[str, Any]) -> Dict[str, Any] | None:
    """Optionally enrich story title, concept, and 4 scene narrations using local Ollama if configured."""
    ollama_url = os.environ.get("OLLAMA_URL", "").strip()
    ollama_model = os.environ.get("OLLAMA_MODEL", "llama3.2").strip()
    if not ollama_url:
        return None

    lang_name = "Hindi (Devanagari script only)" if language == "hi" else "English"
    system_prompt = (
        f"You are an animation scriptwriter. Expand the short prompt into a continuous 4-scene "
        f"20-second 2D animation script in {lang_name}. Return strict JSON with keys: "
        f"title (string), enhanced_concept (string), narrations (array of exactly 4 short sentences, "
        f"each 10 to 14 words so it fits inside 4 seconds of voiceover)."
    )
    payload = {
        "model": ollama_model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": prompt},
        ],
        "stream": False,
        "format": "json",
    }
    try:
        req = urllib.request.Request(
            f"{ollama_url.rstrip('/')}/api/chat",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=12) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
        content = json.loads(raw["message"]["content"])
        narrations = content.get("narrations")
        if isinstance(narrations, list) and len(narrations) == 4 and all(isinstance(n, str) and n.strip() for n in narrations):
            fallback_plan["title"] = str(content.get("title") or fallback_plan["title"]).strip()
            fallback_plan["enhanced_concept"] = str(
                content.get("enhanced_concept") or fallback_plan["enhanced_concept"]
            ).strip()
            for idx, line in enumerate(narrations):
                fallback_plan["scenes"][idx]["narration"] = line.strip()
            fallback_plan["planner_engine"] = f"ollama:{ollama_model}"
            return fallback_plan
    except Exception:
        return None
    return None


def validate_story_plan(plan: Dict[str, Any]) -> None:
    scenes = plan.get("scenes", [])
    if len(scenes) != SCENE_COUNT:
        raise ValueError(f"Story plan must contain exactly {SCENE_COUNT} scenes, got {len(scenes)}")

    total = 0.0
    for idx, scene in enumerate(scenes):
        dur = float(scene["end_sec"]) - float(scene["start_sec"])
        if abs(dur - SCENE_DURATION_SECONDS) > 1e-6:
            raise ValueError(f"Scene {idx + 1} duration must be exactly {SCENE_DURATION_SECONDS}s, got {dur}s")
        total += dur
        if idx > 0:
            prev_end = scenes[idx - 1]["end_state"]
            curr_start = scene["start_state"]
            if prev_end != curr_start:
                raise ValueError(f"Continuity mismatch between Scene {idx} and Scene {idx + 1}")

    if abs(total - TOTAL_DURATION_SECONDS) > 1e-6:
        raise ValueError(f"Total planned duration must be {TOTAL_DURATION_SECONDS}s, got {total}s")


def create_story_plan(prompt: str, language: str) -> Dict[str, Any]:
    clean_prompt = (prompt or "").strip()
    if len(clean_prompt) < 3:
        raise ValueError("Please enter a short story prompt (at least 3 characters).")
    if language not in SUPPORTED_LANGUAGES:
        raise ValueError("Unsupported language. Only Hindi ('hi') and English ('en') are supported.")

    environment = _detect_environment(clean_prompt)
    characters = _detect_characters(clean_prompt)
    props = _detect_props(clean_prompt, environment)

    species_pair = {c["species"] for c in characters}
    if {"fox", "crow"}.issubset(species_pair):
        plan = _build_fox_crow_story(language, characters, environment)
    else:
        plan = _build_general_continuous_story(clean_prompt, language, characters, environment, props)

    plan["prompt"] = clean_prompt
    plan["language"] = language
    plan["total_duration"] = TOTAL_DURATION_SECONDS
    plan["scene_duration"] = SCENE_DURATION_SECONDS
    plan["planner_engine"] = "builtin-bilingual-continuity-v1"

    _try_ollama_enhance(clean_prompt, language, plan)
    validate_story_plan(plan)
    return plan
