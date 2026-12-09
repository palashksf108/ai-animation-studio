"""Continuous 2D cartoon character & environment animation renderer (24 FPS, 480 frames = 20.00s).

Renders layered environments, consistent rigged 2D characters, smooth pose interpolation
across all 4 continuous scenes, lip-sync driven by the audio amplitude envelope, and
camera zoom/pan without any watermarks.
"""

from __future__ import annotations

import math
from typing import Any, Callable, Dict, List, Tuple

from PIL import Image, ImageDraw

FPS = 24
SCENE_FRAMES = 120  # 5.0 seconds * 24 FPS
TOTAL_FRAMES = 480  # 20.0 seconds * 24 FPS


def _hex_to_rgb(hex_color: str) -> Tuple[int, int, int]:
    h = hex_color.lstrip("#")
    return tuple(int(h[i : i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def _lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def _ease_in_out(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def _lerp_color(c1: Tuple[int, int, int], c2: Tuple[int, int, int], t: float) -> Tuple[int, int, int]:
    return (
        int(_lerp(c1[0], c2[0], t)),
        int(_lerp(c1[1], c2[1], t)),
        int(_lerp(c1[2], c2[2], t)),
    )


def _sky_palette(environment: str, lighting: str) -> Tuple[Tuple[int, int, int], Tuple[int, int, int], Tuple[int, int, int]]:
    if environment == "space":
        return (11, 15, 38), (34, 24, 72), (55, 65, 81)
    if lighting == "warm_sunset":
        return (118, 88, 175), (251, 166, 114), (72, 138, 66)
    if lighting == "bright_day":
        return (86, 178, 245), (199, 236, 255), (84, 168, 72)
    return (104, 185, 242), (218, 242, 255), (76, 156, 68)


def _build_backdrop(width: int, height: int, environment: str, lighting: str) -> Image.Image:
    """Pre-render static layered sky, distant hills, and ground for fast 24 FPS compositing."""
    img = Image.new("RGB", (width, height))
    draw = ImageDraw.Draw(img)
    sky_top, sky_bot, ground_col = _sky_palette(environment, lighting)
    horizon_y = int(height * 0.66)

    # Smooth sky gradient in 4px bands for speed
    for y in range(0, horizon_y, 4):
        frac = y / max(1, horizon_y)
        col = _lerp_color(sky_top, sky_bot, frac)
        draw.rectangle([0, y, width, min(horizon_y, y + 4)], fill=col)

    # Sun or moon
    sun_x = int(width * 0.80)
    sun_y = int(height * 0.18)
    sun_r = int(min(width, height) * 0.065)
    if environment == "space":
        draw.ellipse([sun_x - sun_r, sun_y - sun_r, sun_x + sun_r, sun_y + sun_r], fill=(226, 232, 240))
    else:
        draw.ellipse(
            [sun_x - sun_r * 1.5, sun_y - sun_r * 1.5, sun_x + sun_r * 1.5, sun_y + sun_r * 1.5],
            fill=_lerp_color(sky_bot, (255, 242, 178), 0.45),
        )
        draw.ellipse([sun_x - sun_r, sun_y - sun_r, sun_x + sun_r, sun_y + sun_r], fill=(255, 224, 102))

    # Distant rolling hills or city skyline
    if environment == "city":
        b_cols = [(71, 85, 105), (100, 116, 139), (51, 65, 85)]
        step = max(60, width // 12)
        for i, bx in enumerate(range(0, width, step)):
            bh = int(height * (0.16 + ((i * 37) % 18) / 100.0))
            draw.rectangle([bx + 4, horizon_y - bh, bx + step - 4, horizon_y], fill=b_cols[i % len(b_cols)])
    elif environment != "space":
        hill_far = _lerp_color(ground_col, sky_bot, 0.45)
        hill_near = _lerp_color(ground_col, (34, 84, 61), 0.25)
        draw.pieslice([-int(width * 0.1), horizon_y - int(height * 0.22), int(width * 0.55), horizon_y + int(height * 0.22)], 180, 360, fill=hill_far)
        draw.pieslice([int(width * 0.35), horizon_y - int(height * 0.26), int(width * 1.15), horizon_y + int(height * 0.24)], 180, 360, fill=hill_far)
        draw.pieslice([int(width * 0.15), horizon_y - int(height * 0.14), int(width * 0.85), horizon_y + int(height * 0.16)], 180, 360, fill=hill_near)

    # Ground plane
    draw.rectangle([0, horizon_y, width, height], fill=ground_col)

    # Winding footpath or road
    if environment == "city":
        draw.rectangle([0, int(height * 0.72), width, int(height * 0.88)], fill=(75, 85, 99))
        for dx in range(20, width, int(width * 0.08)):
            draw.rectangle([dx, int(height * 0.795), dx + int(width * 0.04), int(height * 0.805)], fill=(250, 204, 21))
    elif environment == "river":
        draw.rectangle([0, int(height * 0.75), width, height], fill=(37, 150, 219))
    elif environment != "space":
        path_col = (214, 180, 128)
        draw.polygon(
            [
                (0, int(height * 0.76)),
                (width, int(height * 0.73)),
                (width, int(height * 0.87)),
                (0, int(height * 0.91)),
            ],
            fill=path_col,
        )
        # Soft grass edge highlights
        draw.rectangle([0, horizon_y, width, horizon_y + 6], fill=_lerp_color(ground_col, (255, 255, 255), 0.15))

    return img


def _draw_cloud(draw: ImageDraw.ImageDraw, cx: float, cy: float, scale: float) -> None:
    col = (255, 255, 255)
    r = 26 * scale
    draw.ellipse([cx - r * 1.6, cy - r * 0.7, cx + r * 1.6, cy + r * 0.9], fill=col)
    draw.ellipse([cx - r * 0.9, cy - r * 1.3, cx + r * 0.6, cy + r * 0.4], fill=col)
    draw.ellipse([cx - r * 0.1, cy - r * 1.0, cx + r * 1.1, cy + r * 0.5], fill=col)


def _draw_tree(draw: ImageDraw.ImageDraw, tx: float, ty: float, scale: float, sway: float, with_branch: bool) -> None:
    trunk_w = 26 * scale
    trunk_h = 165 * scale
    draw.polygon(
        [
            (tx - trunk_w * 0.7, ty),
            (tx + trunk_w * 0.7, ty),
            (tx + trunk_w * 0.45, ty - trunk_h),
            (tx - trunk_w * 0.45, ty - trunk_h),
        ],
        fill=(110, 68, 38),
    )
    if with_branch:
        # Sturdy horizontal branch for crow/bird to perch on
        draw.line(
            [(tx, ty - trunk_h * 0.76), (tx + 95 * scale, ty - trunk_h * 0.84)],
            fill=(110, 68, 38),
            width=max(6, int(14 * scale)),
        )

    canopy_y = ty - trunk_h * 1.05
    r = 68 * scale
    ox = sway * 5.0 * scale
    draw.ellipse([tx - r * 1.25 + ox, canopy_y - r * 0.6, tx + r * 0.25 + ox, canopy_y + r * 0.75], fill=(34, 128, 58))
    draw.ellipse([tx - r * 0.2 + ox, canopy_y - r * 0.55, tx + r * 1.25 + ox, canopy_y + r * 0.75], fill=(42, 148, 68))
    draw.ellipse([tx - r * 0.75 + ox, canopy_y - r * 1.15, tx + r * 0.75 + ox, canopy_y + r * 0.35], fill=(56, 170, 78))


def _draw_water_pot(
    draw: ImageDraw.ImageDraw, px: float, py: float, scale: float, water_level: float, pebbles_count: int, t: float
) -> None:
    pw = 42 * scale
    ph = 52 * scale
    # Shadow
    draw.ellipse([px - pw * 0.9, py - 6 * scale, px + pw * 0.9, py + 10 * scale], fill=(0, 0, 0, 60) if False else (140, 118, 86))
    # Clay body
    draw.ellipse([px - pw, py - ph * 1.45, px + pw, py + 4 * scale], fill=(184, 86, 46), outline=(124, 52, 24), width=max(2, int(3 * scale)))
    # Pot neck & rim
    draw.rectangle([px - pw * 0.52, py - ph * 1.72, px + pw * 0.52, py - ph * 1.32], fill=(184, 86, 46))
    draw.ellipse([px - pw * 0.68, py - ph * 1.85, px + pw * 0.68, py - ph * 1.56], fill=(208, 104, 58), outline=(124, 52, 24), width=max(2, int(2 * scale)))

    # Visible rising water at the rim / top opening!
    if water_level > 0.05:
        water_fill_h = water_level * (ph * 0.24)
        ripple = math.sin(t * 8.0) * 2.0 * scale
        draw.ellipse(
            [
                px - pw * 0.54,
                py - ph * 1.76 - water_fill_h + ripple * 0.2,
                px + pw * 0.54,
                py - ph * 1.60 - water_fill_h * 0.4,
            ],
            fill=(56, 189, 248),
        )

    # Small pebbles beside the pot
    for i in range(max(2, 5 - pebbles_count)):
        sx = px - pw * 1.35 + i * 13 * scale
        sy = py + 2 * scale + (i % 2) * 5 * scale
        draw.ellipse([sx - 6 * scale, sy - 4 * scale, sx + 6 * scale, sy + 4 * scale], fill=(120, 130, 142))


def _draw_face_features(
    draw: ImageDraw.ImageDraw,
    hx: float,
    hy: float,
    hr: float,
    facing: int,
    expression: str,
    mouth_open: float,
    blink: bool,
    beak_color: Tuple[int, int, int] | None = None,
) -> None:
    eye_dx = facing * hr * 0.24
    eye_y = hy - hr * 0.12
    eye_r = max(3.0, hr * 0.16)

    for sign in (-1, 1):
        ex = hx + eye_dx + sign * hr * 0.26
        if blink:
            draw.line([(ex - eye_r, eye_y), (ex + eye_r, eye_y)], fill=(25, 25, 30), width=max(2, int(hr * 0.08)))
        else:
            draw.ellipse([ex - eye_r, eye_y - eye_r, ex + eye_r, eye_y + eye_r], fill=(255, 255, 255), outline=(30, 30, 35), width=1)
            pr = eye_r * 0.55
            px = ex + facing * eye_r * 0.22
            draw.ellipse([px - pr, eye_y - pr, px + pr, eye_y + pr], fill=(20, 24, 32))
            draw.ellipse([px - pr * 0.4, eye_y - pr * 0.6, px + pr * 0.2, eye_y], fill=(255, 255, 255))

        # Eyebrows based on emotion
        brow_y = eye_y - eye_r * 1.45
        tilt = 0.0
        if expression == "sad":
            tilt = -sign * hr * 0.10
        elif expression in ("curious", "surprised"):
            brow_y -= hr * 0.08
        elif expression == "happy":
            brow_y -= hr * 0.04
        draw.line(
            [(ex - eye_r, brow_y - tilt), (ex + eye_r, brow_y + tilt)],
            fill=(28, 28, 32),
            width=max(2, int(hr * 0.08)),
        )

    # Mouth or Beak with real lip-sync!
    mx = hx + facing * hr * 0.42
    my = hy + hr * 0.28
    open_px = mouth_open * hr * 0.34

    if beak_color is not None:
        tip_x = hx + facing * hr * 1.25
        draw.polygon([(mx, my - hr * 0.18), (tip_x, my - open_px * 0.25), (mx, my)], fill=beak_color)
        draw.polygon([(mx, my), (tip_x, my + open_px * 0.65), (mx, my + hr * 0.16)], fill=_lerp_color(beak_color, (180, 90, 0), 0.3))
    else:
        mx = hx + facing * hr * 0.20
        if mouth_open > 0.08:
            draw.ellipse(
                [mx - hr * 0.22, my - hr * 0.08, mx + hr * 0.22, my + hr * 0.08 + open_px],
                fill=(153, 27, 27),
                outline=(30, 30, 35),
                width=2,
            )
        elif expression == "sad":
            draw.arc([mx - hr * 0.22, my, mx + hr * 0.22, my + hr * 0.24], 190, 350, fill=(35, 35, 40), width=max(2, int(hr * 0.08)))
        else:
            draw.arc([mx - hr * 0.24, my - hr * 0.14, mx + hr * 0.24, my + hr * 0.16], 10, 170, fill=(35, 35, 40), width=max(2, int(hr * 0.08)))


def _draw_character(
    draw: ImageDraw.ImageDraw,
    char_cfg: Dict[str, Any],
    cx: float,
    cy: float,
    base_scale: float,
    facing_str: str,
    action: str,
    expression: str,
    mouth_open: float,
    t: float,
) -> None:
    species = char_cfg["species"]
    c_prim = _hex_to_rgb(char_cfg["primary_color"])
    c_sec = _hex_to_rgb(char_cfg["secondary_color"])
    c_acc = _hex_to_rgb(char_cfg["accent_color"])
    c_cloth = _hex_to_rgb(char_cfg["clothing_color"])

    s = base_scale * float(char_cfg.get("scale", 1.0))
    facing = 1 if facing_str == "right" else -1
    blink = (int(t * 10) % 34) == 0

    # Action motion offsets
    walk_cycle = math.sin(t * 10.0) if action in ("walk", "run") else 0.0
    bob = abs(math.sin(t * 10.0)) * 6.0 * s if action in ("walk", "run") else math.sin(t * 3.0) * 2.0 * s
    if action in ("jump", "celebrate"):
        bob = abs(math.sin(t * 7.5)) * 28.0 * s
    elif action == "fly":
        bob = math.sin(t * 12.0) * 10.0 * s

    draw_y = cy - bob

    # Ground shadow
    shadow_r = 34 * s
    draw.ellipse([cx - shadow_r, cy - 5 * s, cx + shadow_r, cy + 9 * s], fill=(122, 108, 82))

    if species == "crow":
        # Bird / Crow articulated rig
        body_rx = 30 * s
        body_ry = 22 * s
        bx = cx
        by = draw_y - 34 * s

        # Legs
        leg_swing = walk_cycle * 8.0 * s
        for side in (-1, 1):
            lx = bx + side * 9 * s + side * leg_swing * 0.3
            draw.line([(lx, by + body_ry * 0.6), (lx, draw_y)], fill=c_acc, width=max(2, int(4 * s)))
            draw.line([(lx, draw_y), (lx + facing * 10 * s, draw_y)], fill=c_acc, width=max(2, int(3 * s)))

        # Tail feathers
        draw.polygon(
            [
                (bx - facing * body_rx * 0.7, by),
                (bx - facing * body_rx * 1.55, by - 14 * s),
                (bx - facing * body_rx * 1.45, by + 10 * s),
            ],
            fill=c_prim,
        )

        # Body & wing
        draw.ellipse([bx - body_rx, by - body_ry, bx + body_rx, by + body_ry], fill=c_prim)
        wing_flap = math.sin(t * 16.0) * 22.0 * s if action in ("fly", "jump", "celebrate") else math.sin(t * 5.0) * 4.0 * s
        draw.polygon(
            [
                (bx - facing * 6 * s, by - 6 * s),
                (bx - facing * 34 * s, by - 10 * s - wing_flap),
                (bx - facing * 12 * s, by + 14 * s),
            ],
            fill=c_sec,
        )

        # Head
        hr = 20 * s
        hx = bx + facing * 20 * s
        hy = by - 22 * s
        draw.ellipse([hx - hr, hy - hr, hx + hr, hy + hr], fill=c_prim)
        _draw_face_features(draw, hx, hy, hr, facing, expression, mouth_open, blink, beak_color=c_acc)
        return

    # Quadruped / Bipedal Cartoon Rig (Fox, Rabbit, Boy, Girl, Robot, Lion, etc.)
    torso_w = 28 * s
    torso_h = 38 * s
    hip_y = draw_y - 30 * s
    chest_y = hip_y - torso_h

    # Wagging tail for animals
    if species in ("fox", "dog", "cat", "lion"):
        wag = math.sin(t * 7.0) * 14.0 * s
        tail_pts = [
            (cx - facing * torso_w * 0.7, hip_y - 6 * s),
            (cx - facing * torso_w * 2.1, hip_y - 26 * s + wag),
            (cx - facing * torso_w * 1.6, hip_y + 4 * s + wag * 0.5),
        ]
        draw.polygon(tail_pts, fill=c_prim)
        if species == "fox":
            draw.ellipse(
                [
                    cx - facing * torso_w * 2.2,
                    hip_y - 32 * s + wag,
                    cx - facing * torso_w * 1.7,
                    hip_y - 12 * s + wag,
                ],
                fill=c_sec,
            )

    # Legs
    leg_len = 28 * s
    for side in (-1, 1):
        stride = walk_cycle * 14.0 * s * side
        lx = cx + side * 11 * s
        draw.line(
            [(lx, hip_y), (lx + stride, draw_y - 2 * s)],
            fill=c_prim if species not in ("human_boy", "human_girl") else (45, 55, 72),
            width=max(4, int(10 * s)),
        )
        draw.ellipse(
            [lx + stride - 8 * s, draw_y - 7 * s, lx + stride + 9 * s, draw_y + 3 * s],
            fill=c_acc,
        )

    # Torso + outfit
    body_fill = c_cloth if species in ("human_boy", "human_girl", "robot") else c_prim
    draw.rounded_rectangle([cx - torso_w, chest_y, cx + torso_w, hip_y + 6 * s], radius=int(14 * s), fill=body_fill)
    if species in ("fox", "cat", "dog", "lion", "rabbit"):
        draw.ellipse([cx - torso_w * 0.55, chest_y + 8 * s, cx + torso_w * 0.55, hip_y + 2 * s], fill=c_sec)
    if char_cfg.get("accessory") == "blue_scarf":
        draw.rounded_rectangle([cx - torso_w * 0.85, chest_y - 2 * s, cx + torso_w * 0.85, chest_y + 11 * s], radius=int(5 * s), fill=c_cloth)
        draw.polygon([(cx + facing * 8 * s, chest_y + 6 * s), (cx + facing * 22 * s, chest_y + 24 * s), (cx + facing * 6 * s, chest_y + 24 * s)], fill=c_cloth)

    # Arms / Paws
    arm_wave = math.sin(t * 9.0) * 16.0 * s if action in ("talk", "celebrate", "interact") else walk_cycle * 12.0 * s
    for side in (-1, 1):
        ax = cx + side * torso_w * 0.9
        ay = chest_y + 12 * s
        hand_x = ax + facing * (14 * s) + side * arm_wave * 0.4
        hand_y = ay + (18 * s if action not in ("celebrate", "talk") else -8 * s * side - abs(arm_wave) * 0.5)
        draw.line([(ax, ay), (hand_x, hand_y)], fill=c_prim, width=max(4, int(8 * s)))
        draw.ellipse([hand_x - 6 * s, hand_y - 6 * s, hand_x + 6 * s, hand_y + 6 * s], fill=c_sec if species == "fox" else c_prim)

    # Head
    hr = 27 * s
    hx = cx + facing * 4 * s
    hy = chest_y - hr * 0.78

    if species == "lion":
        draw.ellipse([hx - hr * 1.32, hy - hr * 1.32, hx + hr * 1.32, hy + hr * 1.32], fill=c_acc)
    elif species == "robot":
        draw.line([(hx, hy - hr), (hx, hy - hr * 1.45)], fill=c_acc, width=max(2, int(4 * s)))
        draw.ellipse([hx - 6 * s, hy - hr * 1.55, hx + 6 * s, hy - hr * 1.35], fill=(250, 204, 21))

    # Ears for animals
    if species in ("fox", "cat"):
        for side in (-1, 1):
            ex = hx + side * hr * 0.55
            draw.polygon([(ex - 11 * s, hy - hr * 0.55), (ex, hy - hr * 1.45), (ex + 11 * s, hy - hr * 0.55)], fill=c_prim)
            draw.polygon([(ex - 6 * s, hy - hr * 0.62), (ex, hy - hr * 1.22), (ex + 6 * s, hy - hr * 0.62)], fill=c_sec)
    elif species == "rabbit":
        for side in (-1, 1):
            ex = hx + side * hr * 0.42
            draw.ellipse([ex - 8 * s, hy - hr * 1.95, ex + 8 * s, hy - hr * 0.65], fill=c_prim)
            draw.ellipse([ex - 4 * s, hy - hr * 1.75, ex + 4 * s, hy - hr * 0.75], fill=c_sec)
    elif species == "dog":
        for side in (-1, 1):
            ex = hx + side * hr * 0.85
            draw.ellipse([ex - 8 * s, hy - hr * 0.3, ex + 8 * s, hy + hr * 0.55], fill=c_acc)

    # Head base
    if species == "robot":
        draw.rounded_rectangle([hx - hr, hy - hr * 0.9, hx + hr, hy + hr * 0.9], radius=int(12 * s), fill=c_prim, outline=c_sec, width=2)
    else:
        draw.ellipse([hx - hr, hy - hr, hx + hr, hy + hr], fill=c_prim)

    # Fox muzzle & hair for humans
    if species == "fox":
        draw.polygon([(hx + facing * hr * 0.2, hy + hr * 0.05), (hx + facing * hr * 1.15, hy + hr * 0.25), (hx + facing * hr * 0.2, hy + hr * 0.55)], fill=c_sec)
        draw.ellipse([hx + facing * hr * 1.02 - 5 * s, hy + hr * 0.16, hx + facing * hr * 1.02 + 5 * s, hy + hr * 0.28], fill=(25, 25, 30))
    elif species in ("human_boy", "human_girl"):
        draw.pieslice([hx - hr * 1.02, hy - hr * 1.08, hx + hr * 1.02, hy + hr * 0.2], 180, 360, fill=c_sec)
        if species == "human_girl":
            draw.ellipse([hx - hr * 1.15, hy - hr * 0.2, hx - hr * 0.7, hy + hr * 0.4], fill=c_sec)
            draw.ellipse([hx - hr * 0.85, hy - hr * 0.95, hx - hr * 0.55, hy - hr * 0.65], fill=c_acc)

    _draw_face_features(draw, hx, hy, hr, facing, expression, mouth_open, blink)


def render_animation_frames(
    plan: Dict[str, Any],
    lipsync_envelope: List[float],
    width: int,
    height: int,
    on_frame_bytes: Callable[[bytes], None],
    on_scene_progress: Callable[[int], None] | None = None,
) -> None:
    """Render all 480 frames (4 continuous 5s scenes) and stream raw RGB bytes to FFmpeg."""
    environment = plan.get("environment", "forest")
    props = plan.get("props", [])
    characters = plan.get("characters", [])
    scenes = plan.get("scenes", [])

    # Pre-cache static backdrops per lighting mode (1-3 cached images total -> fast!)
    backdrop_cache: Dict[str, Image.Image] = {}
    for sc in scenes:
        light = sc.get("lighting", "morning_gold")
        if light not in backdrop_cache:
            backdrop_cache[light] = _build_backdrop(width, height, environment, light)

    base_scale = min(width, height) / 720.0
    prev_frame_img: Image.Image | None = None

    for scene_idx, scene in enumerate(scenes):
        if on_scene_progress:
            on_scene_progress(scene_idx + 1)

        lighting = scene.get("lighting", "morning_gold")
        backdrop = backdrop_cache[lighting]
        start_state = scene["start_state"]
        end_state = scene["end_state"]
        speaker_id = scene.get("speaker_id", "")
        cam = scene.get("camera", {})
        water_level = float(scene.get("water_level", 0.0))
        pebbles_count = int(scene.get("pebbles_count", 0))

        for local_f in range(SCENE_FRAMES):
            global_f = scene_idx * SCENE_FRAMES + local_f
            t = global_f / FPS
            u = _ease_in_out(local_f / max(1, SCENE_FRAMES - 1))

            frame = backdrop.copy()
            draw = ImageDraw.Draw(frame)

            # Vector camera transform (no expensive per-frame bitmap crop/resize!)
            zoom = _lerp(float(cam.get("zoom_start", 1.0)), float(cam.get("zoom_end", 1.0)), u)
            pan_x = _lerp(float(cam.get("pan_x_start", 0.0)), float(cam.get("pan_x_end", 0.0)), u)

            def cam_x(nx: float) -> float:
                return ((nx - 0.5 - pan_x) * zoom + 0.5) * width

            def cam_y(ny: float) -> float:
                return ((ny - 0.5) * zoom + 0.5) * height

            cam_scale = base_scale * zoom

            # Drifting clouds continuously across all 20s
            if environment != "space":
                c1x = ((width * 0.22) + t * 18.0 * base_scale) % (width + 160) - 80
                c2x = ((width * 0.68) + t * 12.0 * base_scale) % (width + 160) - 80
                _draw_cloud(draw, c1x, height * 0.14, base_scale)
                _draw_cloud(draw, c2x, height * 0.22, base_scale * 0.8)

            # Environment props (tree, water pot, bushes)
            sway = math.sin(t * 2.2)
            if "tree" in props:
                _draw_tree(draw, cam_x(0.72), cam_y(0.72), cam_scale * 1.15, sway, with_branch=True)
                _draw_tree(draw, cam_x(0.10), cam_y(0.71), cam_scale * 0.85, -sway, with_branch=False)
            if "water_pot" in props:
                prev_water = float(scenes[scene_idx - 1].get("water_level", water_level)) if scene_idx > 0 else water_level
                interp_water = _lerp(prev_water, water_level, u)
                _draw_water_pot(draw, cam_x(0.56), cam_y(0.75), cam_scale * 1.05, interp_water, pebbles_count, t)

            # Draw characters with smooth continuous interpolation
            mouth_amp = lipsync_envelope[global_f] if global_f < len(lipsync_envelope) else 0.0
            for ch in characters:
                cid = ch["id"]
                st = start_state[cid]
                en = end_state[cid]
                cx = cam_x(_lerp(float(st["x"]), float(en["x"]), u))
                cy = cam_y(_lerp(float(st["y"]), float(en["y"]), u))
                action = en["action"] if u > 0.25 else st["action"]
                expression = en["expression"] if u > 0.35 else st["expression"]
                facing = en["facing"]
                ch_mouth = mouth_amp if cid == speaker_id else 0.0
                _draw_character(draw, ch, cx, cy, cam_scale, facing, action, expression, ch_mouth, t)

            # 6-frame (0.25s) smooth dissolve between scenes while preserving exact position continuity
            if scene_idx > 0 and local_f < 6 and prev_frame_img is not None:
                alpha = (local_f + 1) / 7.0
                frame = Image.blend(prev_frame_img, frame, alpha)

            if local_f == SCENE_FRAMES - 1:
                prev_frame_img = frame
            on_frame_bytes(frame.tobytes())
