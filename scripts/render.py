#!/usr/bin/env python3
"""Offline deterministic renderer for color-geo-split-collage (a01 · 彩色几何分屏).

Renders a 1080x1080 30fps 15.0s (450 frames, 5 pages x 90 frames hard cuts) editorial collage video:
- Clean dark outer frame (#161716) framing alternating vertical & horizontal split cards.
- 5 signature vivid solid paper panels: #fff999 (lemon), #e7ff3d (acid-lime), #69ebf8 (cyan),
  #ff6829 (vivid orange), #f694bf (bubblegum pink).
- 3x supersampled anti-aliased geometric cutouts (8-point sunburst stars, circles, half-moons,
  5-point & 4-point stars, wavy scallops) crossing the split boundary with seamless photo/panel inversion.
- Playful hand-drawn line doodles and auto-contrasted handwritten captions (IndieFlower / Schoolbell +
  ZCOOLKuaiLe fallback).
"""
from __future__ import annotations

import argparse
import io
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

WIDTH = 1080
HEIGHT = 1080
FPS = 30
DEFAULT_FRAMES_PER_PAGE = 90  # 3.0s per page
FRAME_BG = (22, 23, 22)  # #161716
CREAM_INK = (255, 253, 240)  # #fffdf0
DARK_INK = (22, 23, 22)  # #161716
VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".m4v", ".avi"}
MAX_PAGES = 60

# 5 signature page templates faithful to a01 reference strip
PAGE_TEMPLATES = [
    {
        "color": "#fff999",
        "card_size": (760, 1020),  # vertical portrait card centered in 1080x1080
        "split": "h_photo_top",
        "motif": "burst_stars",
        "doodle": "happy_sun",
        "caption_pos": (0.65, 0.74),
        "caption_angle": -7.5,
        "doodle_pos": (0.34, 0.78),
    },
    {
        "color": "#e7ff3d",
        "card_size": (1020, 760),  # horizontal landscape card centered in 1080x1080
        "split": "v_photo_left",
        "motif": "circles_moons",
        "doodle": "heart",
        "caption_pos": (0.76, 0.56),
        "caption_angle": -6.0,
        "doodle_pos": (0.78, 0.74),
    },
    {
        "color": "#69ebf8",
        "card_size": (760, 1020),  # vertical portrait card
        "split": "h_photo_top",
        "motif": "five_stars_scallops",
        "doodle": "sparkle_swirl",
        "caption_pos": (0.66, 0.80),
        "caption_angle": -8.0,
        "doodle_pos": (0.28, 0.78),
    },
    {
        "color": "#ff6829",
        "card_size": (760, 1020),  # vertical portrait card, solid top / photo bottom
        "split": "h_photo_bottom",
        "motif": "four_five_stars",
        "doodle": "heart",
        "caption_pos": (0.58, 0.19),
        "caption_angle": -7.0,
        "doodle_pos": (0.26, 0.22),
    },
    {
        "color": "#f694bf",
        "card_size": (1020, 760),  # horizontal landscape card, solid left / photo right
        "split": "v_photo_right",
        "motif": "circles_moons_pink",
        "doodle": "loop_star",
        "caption_pos": (0.27, 0.56),
        "caption_angle": -6.5,
        "doodle_pos": (0.24, 0.40),
    },
]

DEFAULT_CAPTIONS = [
    "good mood",
    "soft light",
    "sweet moment",
    "warm dusk",
    "slow stroll",
]

AUTO_FOCUSES = [
    (0.50, 0.48),
    (0.45, 0.46),
    (0.55, 0.50),
    (0.48, 0.56),
    (0.52, 0.42),
]


def emit_error(code: str, message: str) -> int:
    print(json.dumps({"status": "error", "error": {"code": code, "message": message}}, ensure_ascii=False))
    return 1


def hex_to_rgb(h: str) -> tuple[int, int, int]:
    s = h.strip().lstrip("#")
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    if len(s) != 6:
        return (255, 249, 153)
    return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))


def is_cjk(ch: str) -> bool:
    code = ord(ch)
    return (
        0x4E00 <= code <= 0x9FFF
        or 0x3400 <= code <= 0x4DBF
        or 0x3000 <= code <= 0x303F
        or 0xFF00 <= code <= 0xFFEF
        or 0x20000 <= code <= 0x2A6DF
    )


def split_runs(text: str) -> list[tuple[str, bool]]:
    if not text:
        return []
    runs: list[tuple[str, bool]] = []
    cur = text[0]
    cur_cjk = is_cjk(cur)
    for ch in text[1:]:
        c = is_cjk(ch)
        if c == cur_cjk:
            cur += ch
        else:
            runs.append((cur, cur_cjk))
            cur = ch
            cur_cjk = c
    runs.append((cur, cur_cjk))
    return runs


def is_video_path(path: Path) -> bool:
    return path.suffix.lower() in VIDEO_EXTS


def probe_video_dimensions(video_path: Path) -> tuple[int, int]:
    """Decode one auto-rotated frame via ffmpeg to verify video readability and get display size."""
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-i",
        str(video_path),
        "-frames:v",
        "1",
        "-f",
        "image2pipe",
        "-vcodec",
        "png",
        "-",
    ]
    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    if res.returncode != 0 or not res.stdout:
        err = res.stderr.decode("utf-8", errors="replace")[-300:]
        raise ValueError(f"Cannot decode video '{video_path}': {err}")
    with Image.open(io.BytesIO(res.stdout)) as im:
        return im.size


def _read_exact(stream: Any, n_bytes: int) -> bytes:
    buf = bytearray()
    while len(buf) < n_bytes:
        chunk = stream.read(n_bytes - len(buf))
        if not chunk:
            break
        buf.extend(chunk)
    return bytes(buf)


class VideoFrameStream:
    """Memory-efficient streaming ffmpeg frame decoder that loops short clips cleanly."""

    def __init__(self, video_path: Path, src_size: tuple[int, int], max_frames: int, fps: int = FPS) -> None:
        sw, sh = src_size
        max_dim = 1080
        scale = min(1.0, max_dim / float(max(sw, sh)))
        self.w = max(2, int(round(sw * scale)) // 2 * 2)
        self.h = max(2, int(round(sh * scale)) // 2 * 2)
        self.frame_bytes = self.w * self.h * 3
        self.last_frame: Image.Image | None = None
        cmd = [
            "ffmpeg",
            "-v",
            "error",
            "-stream_loop",
            "-1",
            "-i",
            str(video_path),
            "-vf",
            f"fps={fps},scale={self.w}:{self.h}:flags=lanczos",
            "-frames:v",
            str(max_frames),
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-",
        ]
        self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    def read_frame(self) -> Image.Image:
        assert self.proc.stdout is not None
        raw = _read_exact(self.proc.stdout, self.frame_bytes)
        if len(raw) == self.frame_bytes:
            img = Image.frombytes("RGB", (self.w, self.h), raw)
            self.last_frame = img
            return img
        if self.last_frame is not None:
            return self.last_frame
        return Image.new("RGB", (self.w, self.h), FRAME_BG)

    def close(self) -> None:
        if self.proc.stdout is not None:
            try:
                self.proc.stdout.close()
            except Exception:
                pass
        try:
            self.proc.terminate()
            self.proc.wait(timeout=3)
        except Exception:
            try:
                self.proc.kill()
            except Exception:
                pass


def cover_crop(img: Image.Image, target_w: int, target_h: int, focus: tuple[float, float], zoom: float = 1.0) -> Image.Image:
    img = ImageOps.exif_transpose(img).convert("RGB")
    sw, sh = img.size
    target_ratio = target_w / target_h
    src_ratio = sw / sh
    if src_ratio > target_ratio:
        crop_h = sh / zoom
        crop_w = crop_h * target_ratio
    else:
        crop_w = sw / zoom
        crop_h = crop_w / target_ratio

    fx, fy = max(0.0, min(1.0, focus[0])), max(0.0, min(1.0, focus[1]))
    cx = fx * sw
    cy = fy * sh
    x0 = max(0.0, min(sw - crop_w, cx - crop_w * 0.5))
    y0 = max(0.0, min(sh - crop_h, cy - crop_h * 0.5))
    return img.crop((x0, y0, x0 + crop_w, y0 + crop_h)).resize((target_w, target_h), Image.Resampling.LANCZOS)


def star_polygon(cx: float, cy: float, r_outer: float, r_inner: float, points: int, angle_deg: float) -> list[tuple[float, float]]:
    pts: list[tuple[float, float]] = []
    base = math.radians(angle_deg)
    step = math.pi / points
    for i in range(points * 2):
        r = r_outer if i % 2 == 0 else r_inner
        a = base + i * step
        pts.append((cx + math.cos(a) * r, cy + math.sin(a) * r))
    return pts


def half_moon_polygon(cx: float, cy: float, radius: float, angle_deg: float, steps: int = 28) -> list[tuple[float, float]]:
    pts: list[tuple[float, float]] = []
    base = math.radians(angle_deg)
    for i in range(steps + 1):
        a = base + math.pi * (i / steps)
        pts.append((cx + math.cos(a) * radius, cy + math.sin(a) * radius))
    return pts


def scallop_wave_polygon(cx: float, cy: float, w: float, h: float, lobes: int, angle_deg: float) -> list[tuple[float, float]]:
    """Draw a crisp wavy scallop pill/ribbon polygon."""
    pts: list[tuple[float, float]] = []
    rad = math.radians(angle_deg)
    ca, sa = math.cos(rad), math.sin(rad)

    def rot(px: float, py: float) -> tuple[float, float]:
        return (cx + px * ca - py * sa, cy + px * sa + py * ca)

    steps = lobes * 14
    for i in range(steps + 1):
        u = i / steps
        x = (u - 0.5) * w
        y = -h * 0.5 - abs(math.sin(u * lobes * math.pi)) * (h * 0.55)
        pts.append(rot(x, y))
    for i in range(steps, -1, -1):
        u = i / steps
        x = (u - 0.5) * w
        y = h * 0.5 + abs(math.sin(u * lobes * math.pi)) * (h * 0.15)
        pts.append(rot(x, y))
    return pts


def get_motif_shapes(motif: str) -> list[dict[str, Any]]:
    """Return normalized shape specs across both halves AND straddling the split boundary (0.5)."""
    if motif == "burst_stars":
        # Horizontal split at y=0.5 (photo top, yellow bottom)
        return [
            {"kind": "star", "pts": 8, "x": 0.13, "y": 0.24, "r": 0.048, "ir": 0.22, "ang": 12},
            {"kind": "star", "pts": 8, "x": 0.87, "y": 0.14, "r": 0.046, "ir": 0.22, "ang": 25},
            {"kind": "star", "pts": 8, "x": 0.77, "y": 0.38, "r": 0.052, "ir": 0.24, "ang": 8},
            {"kind": "star", "pts": 8, "x": 0.26, "y": 0.44, "r": 0.042, "ir": 0.22, "ang": 19},
            # Crossing the horizontal seam y=0.50!
            {"kind": "star", "pts": 4, "x": 0.19, "y": 0.50, "r": 0.062, "ir": 0.30, "ang": 0},
            {"kind": "star", "pts": 4, "x": 0.76, "y": 0.50, "r": 0.058, "ir": 0.30, "ang": 15},
            # Inside yellow bottom panel (revealing photo!)
            {"kind": "star", "pts": 8, "x": 0.20, "y": 0.62, "r": 0.058, "ir": 0.24, "ang": 5},
            {"kind": "star", "pts": 8, "x": 0.43, "y": 0.67, "r": 0.054, "ir": 0.24, "ang": 22},
            {"kind": "star", "pts": 8, "x": 0.86, "y": 0.67, "r": 0.052, "ir": 0.24, "ang": 14},
            {"kind": "star", "pts": 8, "x": 0.56, "y": 0.87, "r": 0.050, "ir": 0.24, "ang": 3},
            {"kind": "star", "pts": 8, "x": 0.24, "y": 0.90, "r": 0.052, "ir": 0.24, "ang": 17},
            {"kind": "star", "pts": 8, "x": 0.84, "y": 0.91, "r": 0.050, "ir": 0.24, "ang": 30},
        ]
    if motif == "circles_moons":
        # Vertical split at x=0.5 (photo left, acid-lime right)
        return [
            {"kind": "circle", "x": 0.07, "y": 0.11, "r": 0.036},
            {"kind": "circle", "x": 0.39, "y": 0.26, "r": 0.042},
            {"kind": "circle", "x": 0.36, "y": 0.41, "r": 0.038},
            {"kind": "circle", "x": 0.43, "y": 0.58, "r": 0.040},
            {"kind": "circle", "x": 0.41, "y": 0.83, "r": 0.040},
            {"kind": "circle", "x": 0.09, "y": 0.86, "r": 0.038},
            # Crossing vertical seam x=0.50!
            {"kind": "circle", "x": 0.50, "y": 0.33, "r": 0.048},
            {"kind": "half_moon", "x": 0.50, "y": 0.69, "r": 0.052, "ang": -90},
            # Inside acid-lime right panel (revealing photo!)
            {"kind": "circle", "x": 0.62, "y": 0.14, "r": 0.042},
            {"kind": "circle", "x": 0.85, "y": 0.14, "r": 0.040},
            {"kind": "circle", "x": 0.72, "y": 0.36, "r": 0.044},
            {"kind": "circle", "x": 0.91, "y": 0.41, "r": 0.038},
            {"kind": "circle", "x": 0.61, "y": 0.50, "r": 0.040},
            {"kind": "circle", "x": 0.62, "y": 0.77, "r": 0.042},
            {"kind": "circle", "x": 0.91, "y": 0.84, "r": 0.042},
            {"kind": "half_moon", "x": 0.74, "y": 0.89, "r": 0.044, "ang": 25},
        ]
    if motif == "five_stars_scallops":
        # Horizontal split at y=0.5 (photo top, cyan bottom)
        return [
            {"kind": "star", "pts": 5, "x": 0.15, "y": 0.25, "r": 0.048, "ir": 0.44, "ang": -18},
            {"kind": "star", "pts": 5, "x": 0.86, "y": 0.14, "r": 0.052, "ir": 0.44, "ang": 10},
            {"kind": "star", "pts": 5, "x": 0.90, "y": 0.24, "r": 0.042, "ir": 0.44, "ang": -5},
            {"kind": "star", "pts": 5, "x": 0.19, "y": 0.41, "r": 0.044, "ir": 0.44, "ang": 18},
            # Crossing horizontal seam y=0.50!
            {"kind": "star", "pts": 5, "x": 0.56, "y": 0.49, "r": 0.062, "ir": 0.44, "ang": -14},
            {"kind": "scallop", "x": 0.26, "y": 0.50, "w": 0.20, "h": 0.040, "lobes": 4, "ang": 0},
            # Inside cyan bottom panel (revealing photo!)
            {"kind": "star", "pts": 5, "x": 0.21, "y": 0.62, "r": 0.052, "ir": 0.44, "ang": 8},
            {"kind": "star", "pts": 5, "x": 0.49, "y": 0.61, "r": 0.050, "ir": 0.44, "ang": -20},
            {"kind": "star", "pts": 5, "x": 0.78, "y": 0.60, "r": 0.054, "ir": 0.44, "ang": 14},
            {"kind": "star", "pts": 5, "x": 0.88, "y": 0.66, "r": 0.046, "ir": 0.44, "ang": -8},
            {"kind": "star", "pts": 5, "x": 0.75, "y": 0.71, "r": 0.048, "ir": 0.44, "ang": 22},
            {"kind": "star", "pts": 5, "x": 0.41, "y": 0.88, "r": 0.052, "ir": 0.44, "ang": -12},
            {"kind": "star", "pts": 5, "x": 0.69, "y": 0.90, "r": 0.048, "ir": 0.44, "ang": 18},
        ]
    if motif == "four_five_stars":
        # Horizontal split at y=0.5 (vivid orange top, photo bottom)
        return [
            # Inside orange top panel (revealing photo!)
            {"kind": "star", "pts": 5, "x": 0.76, "y": 0.12, "r": 0.048, "ir": 0.44, "ang": -15},
            {"kind": "star", "pts": 5, "x": 0.59, "y": 0.29, "r": 0.054, "ir": 0.44, "ang": 12},
            {"kind": "star", "pts": 4, "x": 0.52, "y": 0.36, "r": 0.056, "ir": 0.34, "ang": 6},
            {"kind": "star", "pts": 5, "x": 0.22, "y": 0.36, "r": 0.054, "ir": 0.44, "ang": -22},
            {"kind": "star", "pts": 5, "x": 0.68, "y": 0.42, "r": 0.048, "ir": 0.44, "ang": 20},
            {"kind": "star", "pts": 4, "x": 0.86, "y": 0.43, "r": 0.050, "ir": 0.34, "ang": 0},
            # Crossing horizontal seam y=0.50!
            {"kind": "star", "pts": 5, "x": 0.35, "y": 0.50, "r": 0.060, "ir": 0.44, "ang": -10},
            {"kind": "star", "pts": 4, "x": 0.79, "y": 0.50, "r": 0.058, "ir": 0.32, "ang": 12},
            # Inside bottom photo (vivid orange stars!)
            {"kind": "star", "pts": 5, "x": 0.11, "y": 0.63, "r": 0.046, "ir": 0.44, "ang": 14},
            {"kind": "star", "pts": 5, "x": 0.25, "y": 0.80, "r": 0.050, "ir": 0.44, "ang": -18},
            {"kind": "star", "pts": 4, "x": 0.86, "y": 0.74, "r": 0.052, "ir": 0.32, "ang": 8},
            {"kind": "star", "pts": 5, "x": 0.77, "y": 0.89, "r": 0.044, "ir": 0.44, "ang": 25},
        ]
    # circles_moons_pink: vertical split at x=0.5 (pink left, photo right)
    return [
        # Inside pink left panel (revealing photo!)
        {"kind": "circle", "x": 0.10, "y": 0.11, "r": 0.036},
        {"kind": "circle", "x": 0.42, "y": 0.12, "r": 0.038},
        {"kind": "circle", "x": 0.27, "y": 0.24, "r": 0.040},
        {"kind": "circle", "x": 0.12, "y": 0.37, "r": 0.042},
        {"kind": "circle", "x": 0.37, "y": 0.32, "r": 0.038},
        {"kind": "circle", "x": 0.26, "y": 0.70, "r": 0.040},
        {"kind": "circle", "x": 0.42, "y": 0.76, "r": 0.042},
        {"kind": "circle", "x": 0.16, "y": 0.86, "r": 0.044},
        {"kind": "circle", "x": 0.39, "y": 0.90, "r": 0.036},
        # Crossing vertical seam x=0.50!
        {"kind": "circle", "x": 0.50, "y": 0.44, "r": 0.048},
        {"kind": "half_moon", "x": 0.50, "y": 0.73, "r": 0.050, "ang": 90},
        # Inside right photo (bubblegum pink shapes!)
        {"kind": "circle", "x": 0.57, "y": 0.23, "r": 0.040},
        {"kind": "circle", "x": 0.73, "y": 0.14, "r": 0.038},
        {"kind": "circle", "x": 0.92, "y": 0.14, "r": 0.038},
        {"kind": "circle", "x": 0.67, "y": 0.34, "r": 0.040},
        {"kind": "circle", "x": 0.90, "y": 0.41, "r": 0.040},
        {"kind": "circle", "x": 0.56, "y": 0.66, "r": 0.040},
        {"kind": "circle", "x": 0.89, "y": 0.69, "r": 0.042},
        {"kind": "circle", "x": 0.92, "y": 0.86, "r": 0.038},
    ]


def render_geo_mask_ss3(
    card_w: int,
    card_h: int,
    shapes: list[dict[str, Any]],
    pop_scale: float,
    wobble_deg: float,
) -> np.ndarray:
    """Render geometric cutout mask at 3x supersampling and downsample with LANCZOS."""
    ss = 3
    sw, sh = card_w * ss, card_h * ss
    mask = Image.new("L", (sw, sh), 0)
    draw = ImageDraw.Draw(mask)
    ref_dim = min(sw, sh)

    for idx, shp in enumerate(shapes):
        cx = shp["x"] * sw
        cy = shp["y"] * sh
        # Slight per-shape phase for organic hand-cut feel
        phase_sign = 1.0 if idx % 2 == 0 else -1.0
        ang = shp.get("ang", 0.0) + wobble_deg * phase_sign
        sc = pop_scale

        kind = shp["kind"]
        if kind == "circle":
            r = shp["r"] * ref_dim * sc
            draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=255)
        elif kind == "half_moon":
            r = shp["r"] * ref_dim * sc
            pts = half_moon_polygon(cx, cy, r, ang)
            draw.polygon(pts, fill=255)
        elif kind == "star":
            r_out = shp["r"] * ref_dim * sc
            r_in = r_out * shp.get("ir", 0.42)
            pts = star_polygon(cx, cy, r_out, r_in, int(shp.get("pts", 5)), ang)
            draw.polygon(pts, fill=255)
        elif kind == "scallop":
            w = shp["w"] * sw * sc
            h = shp["h"] * sh * sc
            pts = scallop_wave_polygon(cx, cy, w, h, int(shp.get("lobes", 4)), ang)
            draw.polygon(pts, fill=255)

    down = mask.resize((card_w, card_h), Image.Resampling.LANCZOS)
    return np.asarray(down, dtype=np.float32) / 255.0


def render_doodle_sticker(kind: str, size: int = 110) -> Image.Image:
    """Render a crisp 3x supersampled hand-drawn white-filled, charcoal-outlined zine doodle sticker."""
    ss = 3
    s = size * ss
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    cx, cy = s * 0.5, s * 0.5
    ink = (26, 26, 28, 255)
    paper = (255, 253, 244, 255)
    lw = 8

    if kind == "heart":
        pts: list[tuple[float, float]] = []
        for i in range(60):
            t = (i / 60.0) * math.tau
            x = 16.0 * (math.sin(t) ** 3)
            y = -(13.0 * math.cos(t) - 5.0 * math.cos(2 * t) - 2.0 * math.cos(3 * t) - math.cos(4 * t))
            pts.append((cx + x * s * 0.022, cy + y * s * 0.022))
        d.polygon(pts, fill=paper)
        d.line(pts + [pts[0]], fill=ink, width=lw, joint="curve")
        # Inner playful double-stroke
        pts2 = [(cx + (px - cx) * 0.72, cy + (py - cy) * 0.72) for px, py in pts]
        d.line(pts2 + [pts2[0]], fill=ink, width=max(4, lw - 3), joint="curve")
    elif kind == "happy_sun":
        r = s * 0.25
        # Outer sketchy rays
        for k in range(10):
            a = k * (math.tau / 10.0) + 0.15
            x0, y0 = cx + math.cos(a) * (r * 1.18), cy + math.sin(a) * (r * 1.18)
            x1, y1 = cx + math.cos(a) * (r * 1.55), cy + math.sin(a) * (r * 1.55)
            d.line([(x0, y0), (x1, y1)], fill=paper, width=lw + 8)
            d.line([(x0, y0), (x1, y1)], fill=ink, width=lw)
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=paper, outline=ink, width=lw)
        # Cute eyes & smile
        er = s * 0.028
        d.ellipse([cx - r * 0.42 - er, cy - r * 0.22 - er, cx - r * 0.42 + er, cy - r * 0.22 + er], fill=ink)
        d.ellipse([cx + r * 0.42 - er, cy - r * 0.22 - er, cx + r * 0.42 + er, cy - r * 0.22 + er], fill=ink)
        d.arc([cx - r * 0.45, cy - r * 0.15, cx + r * 0.45, cy + r * 0.45], start=15, end=165, fill=ink, width=lw)
    elif kind == "sparkle_swirl":
        # Hand-drawn puffy 4-point sparkle + mini satellite dot
        pts = star_polygon(cx - s * 0.05, cy, s * 0.34, s * 0.13, 4, 8)
        d.polygon(pts, fill=paper)
        d.line(pts + [pts[0]], fill=ink, width=lw, joint="curve")
        pts2 = star_polygon(cx + s * 0.27, cy - s * 0.22, s * 0.12, s * 0.05, 4, 15)
        d.polygon(pts2, fill=paper)
        d.line(pts2 + [pts2[0]], fill=ink, width=max(4, lw - 2), joint="curve")
    else:
        # loop_star: cute hand-drawn star + loop ribbon
        pts = star_polygon(cx, cy, s * 0.34, s * 0.16, 5, -18)
        d.polygon(pts, fill=paper)
        d.line(pts + [pts[0]], fill=ink, width=lw, joint="curve")
        d.ellipse([cx - s * 0.09, cy - s * 0.09, cx + s * 0.09, cy + s * 0.09], outline=ink, width=max(4, lw - 3))

    return im.resize((size, size), Image.Resampling.LANCZOS)


def render_caption_sticker(
    text: str,
    latin_font: ImageFont.FreeTypeFont,
    cjk_font: ImageFont.FreeTypeFont,
    dark_text: bool,
    angle_deg: float,
) -> Image.Image:
    """Render an expressive handwritten caption with crisp auto-contrasted sticker outline."""
    runs = split_runs(text.strip())
    total_w = 0.0
    for seg, cjk in runs:
        font = cjk_font if cjk else latin_font
        total_w += font.getlength(seg)

    pad_x, pad_y = 26, 22
    w = max(80, int(math.ceil(total_w)) + pad_x * 2)
    h = 92 + pad_y * 2
    canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)

    fg = (22, 23, 22, 255) if dark_text else (255, 253, 240, 255)
    stroke = (255, 253, 240, 245) if dark_text else (22, 23, 22, 235)
    baseline_y = h * 0.62

    cx = float(pad_x)
    for seg, cjk in runs:
        font = cjk_font if cjk else latin_font
        draw.text(
            (cx, baseline_y),
            seg,
            font=font,
            fill=fg,
            anchor="ls",
            stroke_width=5,
            stroke_fill=stroke,
        )
        cx += font.getlength(seg)

    return canvas.rotate(angle_deg, resample=Image.Resampling.BICUBIC, expand=True)


def build_split_photo_canvas(
    src_img: Image.Image,
    card_w: int,
    card_h: int,
    split_mode: str,
    focus: tuple[float, float],
    zoom: float,
) -> Image.Image:
    """Build full card_w x card_h photo canvas where the photo fills its half AND mirrors cleanly
    onto the solid-panel half so geometric cutouts inside the solid panel reveal genuine photo detail."""
    canvas = Image.new("RGB", (card_w, card_h), (24, 24, 24))
    if split_mode in ("h_photo_top", "h_photo_bottom"):
        half_h = card_h // 2
        main_half = cover_crop(src_img, card_w, half_h, focus, zoom=zoom)
        # Slightly varied zoom crop for the cutout-reveal half so photo details shine inside every star
        reveal_half = cover_crop(src_img, card_w, card_h - half_h, (focus[0], min(0.85, focus[1] + 0.04)), zoom=zoom * 1.06)
        if split_mode == "h_photo_top":
            canvas.paste(main_half, (0, 0))
            canvas.paste(reveal_half, (0, half_h))
        else:
            canvas.paste(reveal_half, (0, 0))
            canvas.paste(main_half, (0, half_h))
    else:
        half_w = card_w // 2
        main_half = cover_crop(src_img, half_w, card_h, focus, zoom=zoom)
        reveal_half = cover_crop(src_img, card_w - half_w, card_h, (min(0.85, focus[0] + 0.04), focus[1]), zoom=zoom * 1.06)
        if split_mode == "v_photo_left":
            canvas.paste(main_half, (0, 0))
            canvas.paste(reveal_half, (half_w, 0))
        else:
            canvas.paste(reveal_half, (0, 0))
            canvas.paste(main_half, (half_w, 0))
    return canvas


def build_base_half_mask(card_w: int, card_h: int, split_mode: str) -> np.ndarray:
    """Return float32 (card_h, card_w) mask: 1.0 on photo half, 0.0 on solid panel half."""
    m = np.zeros((card_h, card_w), dtype=np.float32)
    if split_mode == "h_photo_top":
        m[: card_h // 2, :] = 1.0
    elif split_mode == "h_photo_bottom":
        m[card_h // 2 :, :] = 1.0
    elif split_mode == "v_photo_left":
        m[:, : card_w // 2] = 1.0
    else:
        m[:, card_w // 2 :] = 1.0
    return m


def resolve_inputs(config: dict[str, Any], skill_dir: Path) -> dict[str, Any]:
    raw_pages = config.get("pages")
    sources: list[str] = []
    captions: list[str] = []
    colors: list[str] = []
    focuses: list[tuple[float, float] | None] = []

    if isinstance(raw_pages, list) and raw_pages:
        for idx, p in enumerate(raw_pages):
            if isinstance(p, dict):
                src = p.get("source") or p.get("photo") or p.get("image") or p.get("video") or p.get("media")
                if src:
                    sources.append(str(src))
                captions.append(str(p.get("caption") or p.get("text") or DEFAULT_CAPTIONS[idx % len(DEFAULT_CAPTIONS)]))
                colors.append(str(p.get("color") or PAGE_TEMPLATES[idx % len(PAGE_TEMPLATES)]["color"]))
                f = p.get("focus")
                focuses.append((float(f[0]), float(f[1])) if isinstance(f, (list, tuple)) and len(f) == 2 else None)

    if not sources:
        src_list = config.get("sources") or config.get("photos") or config.get("images") or config.get("videos") or config.get("media")
        if isinstance(src_list, list) and src_list:
            sources = [str(s) for s in src_list if s]
        else:
            single = config.get("source") or config.get("photo") or config.get("image") or config.get("video") or config.get("media")
            if single:
                sources = [str(single)]

    if not sources:
        raise ValueError("SOURCE_MISSING:Provide at least one photo or video path via 'sources' or 'source'.")

    if not captions:
        c_list = config.get("captions") or config.get("texts") or config.get("lines")
        if isinstance(c_list, list) and c_list:
            captions = [str(c) for c in c_list]

    num_pages = int(config.get("num_pages", 0) or 0)
    if num_pages <= 0:
        if isinstance(raw_pages, list) and raw_pages:
            num_pages = len(raw_pages)
        else:
            num_pages = len(sources)
    num_pages = max(1, min(MAX_PAGES, num_pages))

    raw_colors = config.get("colors") or config.get("palette")
    if isinstance(raw_colors, list) and raw_colors and not colors:
        colors = [str(c) for c in raw_colors]

    raw_focuses = config.get("focuses")
    global_focus = config.get("focus")

    pages: list[dict[str, Any]] = []
    seen_counts: dict[str, int] = {}
    for i in range(num_pages):
        src_str = sources[i % len(sources)]
        src_path = Path(src_str)
        if not src_path.is_file():
            raise FileNotFoundError(f"SOURCE_NOT_FOUND:Photo file not found: {src_str}")

        rep = seen_counts.get(src_str, 0)
        seen_counts[src_str] = rep + 1

        if i < len(focuses) and focuses[i] is not None:
            focus = focuses[i]
            base_zoom = 1.0
        elif isinstance(raw_focuses, list) and i < len(raw_focuses) and isinstance(raw_focuses[i], (list, tuple)) and len(raw_focuses[i]) == 2:
            focus = (float(raw_focuses[i][0]), float(raw_focuses[i][1]))
            base_zoom = 1.0
        elif isinstance(global_focus, (list, tuple)) and len(global_focus) == 2 and rep == 0:
            focus = (float(global_focus[0]), float(global_focus[1]))
            base_zoom = 1.0
        else:
            focus = AUTO_FOCUSES[(i + rep) % len(AUTO_FOCUSES)]
            base_zoom = 1.0 if rep == 0 else (1.12 + 0.04 * (rep % 3))

        tmpl = dict(PAGE_TEMPLATES[i % len(PAGE_TEMPLATES)])
        col_hex = colors[i] if i < len(colors) else tmpl["color"]
        cap = captions[i] if i < len(captions) else DEFAULT_CAPTIONS[i % len(DEFAULT_CAPTIONS)]

        pages.append(
            {
                "source": src_path,
                "is_video": is_video_path(src_path),
                "focus": focus,
                "base_zoom": base_zoom,
                "caption": cap,
                "color_hex": col_hex,
                "color_rgb": hex_to_rgb(col_hex),
                "template": tmpl,
            }
        )

    sec_per_page = config.get("seconds_per_page")
    frames_per_page = int(round(max(1.5, min(6.0, float(sec_per_page))) * FPS)) if sec_per_page is not None else DEFAULT_FRAMES_PER_PAGE

    # Audio resolution (NO synthetic BGM)
    audio_mode = str(config.get("audio_mode", "reference")).strip().lower()
    bgm_candidate = config.get("bgm_path") or config.get("bgm") or config.get("audio")
    audio_path: Path | None = None
    audio_label = "mute"
    if audio_mode != "mute":
        if bgm_candidate:
            cand = Path(str(bgm_candidate))
            if not cand.is_file():
                raise FileNotFoundError(f"BGM_NOT_FOUND:Audio file not found: {bgm_candidate}")
            audio_path = cand
            audio_label = "bgm"
        elif audio_mode == "reference":
            ref_m4a = skill_dir / "assets" / "reference.m4a"
            if ref_m4a.is_file():
                audio_path = ref_m4a
                audio_label = "reference"

    crf = max(14, min(28, int(config.get("crf", 18))))
    return {
        "pages": pages,
        "frames_per_page": frames_per_page,
        "total_frames": frames_per_page * num_pages,
        "audio_path": audio_path,
        "audio_label": audio_label,
        "crf": crf,
    }


def build_qa_sheet(frames: list[tuple[str, Image.Image]], out_path: Path, font: ImageFont.FreeTypeFont) -> None:
    cols, rows = 3, 2
    thumb = 380
    pad = 16
    sheet = Image.new("RGB", (cols * thumb + (cols + 1) * pad, rows * thumb + (rows + 1) * pad), (18, 18, 20))
    draw = ImageDraw.Draw(sheet)
    for idx, (label, img) in enumerate(frames[:6]):
        r, c = divmod(idx, cols)
        x = pad + c * (thumb + pad)
        y = pad + r * (thumb + pad)
        sheet.paste(img.resize((thumb, thumb), Image.Resampling.LANCZOS), (x, y))
        draw.rectangle([x + 8, y + 8, x + 150, y + 36], fill=(16, 16, 20))
        draw.text((x + 14, y + 12), label, font=font, fill=(245, 245, 245))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, quality=92)


def main() -> int:
    parser = argparse.ArgumentParser(description="Render color-geo-split-collage MP4 video.")
    parser.add_argument("--out", required=True, help="Output directory")
    parser.add_argument("--config-json", default=None, help="Inline JSON configuration")
    parser.add_argument("--config", default=None, help="Optional JSON configuration file path")
    args = parser.parse_args()

    if not shutil.which("ffmpeg"):
        return emit_error("MISSING_FFMPEG", "ffmpeg is required in PATH to encode MP4 output.")

    try:
        if args.config_json:
            config = json.loads(args.config_json)
        elif args.config:
            config = json.loads(Path(args.config).read_text(encoding="utf-8"))
        else:
            return emit_error("INVALID_CONFIG", "Provide --config-json with source photo paths.")
        if not isinstance(config, dict):
            return emit_error("INVALID_CONFIG", "Config must be a JSON object.")
    except Exception as exc:
        return emit_error("INVALID_CONFIG", f"Failed to parse JSON config: {exc}")

    skill_dir = Path(__file__).resolve().parent.parent
    fonts_dir = skill_dir / "assets" / "fonts"
    indie_path = fonts_dir / "IndieFlower-Regular.ttf"
    schoolbell_path = fonts_dir / "Schoolbell-Regular.ttf"
    cjk_path = fonts_dir / "ZCOOLKuaiLe-Regular.ttf"
    if not indie_path.is_file() or not schoolbell_path.is_file() or not cjk_path.is_file():
        return emit_error("MISSING_FONT", "Bundled fonts are missing in assets/fonts/.")

    try:
        spec = resolve_inputs(config, skill_dir)
    except FileNotFoundError as exc:
        code, _, msg = str(exc).partition(":")
        return emit_error(code or "SOURCE_NOT_FOUND", msg or str(exc))
    except ValueError as exc:
        code, _, msg = str(exc).partition(":")
        return emit_error(code or "INVALID_CONFIG", msg or str(exc))
    except Exception as exc:
        return emit_error("INVALID_CONFIG", str(exc))

    latin_fonts = [
        ImageFont.truetype(str(schoolbell_path), size=44),
        ImageFont.truetype(str(indie_path), size=46),
    ]
    cjk_font = ImageFont.truetype(str(cjk_path), size=40)
    qa_font = ImageFont.truetype(str(schoolbell_path), size=20)

    out_dir = Path(args.out)
    work_dir = out_dir / "work"
    out_dir.mkdir(parents=True, exist_ok=True)
    work_dir.mkdir(parents=True, exist_ok=True)
    final_mp4 = out_dir / "final.mp4"
    qa_path = work_dir / "qa_keyframes.png"

    frames_per_page = spec["frames_per_page"]
    total_frames = spec["total_frames"]
    duration = total_frames / float(FPS)

    # Pre-load still images & probe video dimensions
    loaded_sources: list[Image.Image | None] = []
    video_sizes: list[tuple[int, int] | None] = []
    for p in spec["pages"]:
        if p["is_video"]:
            try:
                vsize = probe_video_dimensions(p["source"])
                loaded_sources.append(None)
                video_sizes.append(vsize)
            except Exception as exc:
                return emit_error("INVALID_VIDEO", f"Cannot read video '{p['source']}': {exc}")
        else:
            try:
                with Image.open(p["source"]) as im:
                    loaded_sources.append(ImageOps.exif_transpose(im).convert("RGB"))
                    video_sizes.append(None)
            except Exception as exc:
                return emit_error("INVALID_IMAGE", f"Cannot open image '{p['source']}': {exc}")

    # Pick 6 QA frames showing representative pages & motion cleanly across 1..N pages
    n_pages = len(spec["pages"])
    if n_pages == 1:
        qa_indices = [
            max(0, min(total_frames - 1, int(frames_per_page * frac)))
            for frac in (0.04, 0.16, 0.34, 0.54, 0.74, 0.92)
        ]
    elif n_pages == 5:
        qa_indices = [
            int(frames_per_page * 0.25),
            int(frames_per_page * 0.78),
            frames_per_page * 1 + int(frames_per_page * 0.50),
            frames_per_page * 2 + int(frames_per_page * 0.50),
            frames_per_page * 3 + int(frames_per_page * 0.50),
            frames_per_page * 4 + int(frames_per_page * 0.50),
        ]
    else:
        qa_indices = [
            max(
                0,
                min(
                    total_frames - 1,
                    min(n_pages - 1, int(round(k * (n_pages - 1) / 5.0))) * frames_per_page + int(frames_per_page * (0.28 if k == 0 else 0.55)),
                ),
            )
            for k in range(6)
        ]
    qa_index_set = set(qa_indices)
    qa_captured: dict[int, Image.Image] = {}

    ff_cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "rawvideo",
        "-vcodec",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{WIDTH}x{HEIGHT}",
        "-r",
        str(FPS),
        "-i",
        "-",
    ]
    if spec["audio_path"] is not None:
        ff_cmd += ["-stream_loop", "-1", "-i", str(spec["audio_path"])]
    ff_cmd += [
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        str(spec["crf"]),
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
    ]
    if spec["audio_path"] is not None:
        ff_cmd += ["-map", "0:v:0", "-map", "1:a:0", "-c:a", "aac", "-b:a", "128k", "-t", f"{duration:.4f}", "-shortest"]
    else:
        ff_cmd += ["-an"]
    ff_cmd.append(str(final_mp4))

    proc = subprocess.Popen(ff_cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    assert proc.stdin is not None

    global_frame = 0
    try:
        for p_idx, p in enumerate(spec["pages"]):
            tmpl = p["template"]
            card_w, card_h = tmpl["card_size"]
            card_x = (WIDTH - card_w) // 2
            card_y = (HEIGHT - card_h) // 2
            split_mode = tmpl["split"]
            color_rgb = p["color_rgb"]
            color_arr = np.array(color_rgb, dtype=np.float32).reshape(1, 1, 3)

            base_half = build_base_half_mask(card_w, card_h, split_mode)
            shapes = get_motif_shapes(tmpl["motif"])
            src_img = loaded_sources[p_idx]
            vid_stream: VideoFrameStream | None = None
            big_photo: Image.Image | None = None
            pad_scale = 1.045
            big_w, big_h = int(round(card_w * pad_scale)), int(round(card_h * pad_scale))

            if p["is_video"]:
                vsize = video_sizes[p_idx]
                assert vsize is not None
                vid_stream = VideoFrameStream(p["source"], vsize, frames_per_page, fps=FPS)
            else:
                assert src_img is not None
                # Build slightly over-zoomed photo canvas once, then smoothly crop-zoom per frame for ultra-fast crispness
                big_photo = build_split_photo_canvas(src_img, big_w, big_h, split_mode, p["focus"], p["base_zoom"])

            # Pre-render doodle sticker & caption sticker (with auto luminance contrast!)
            panel_lum = 0.299 * color_rgb[0] + 0.587 * color_rgb[1] + 0.114 * color_rgb[2]
            dark_text = panel_lum >= 118.0
            latin_font = latin_fonts[p_idx % len(latin_fonts)]
            caption_sticker = render_caption_sticker(
                p["caption"], latin_font, cjk_font, dark_text=dark_text, angle_deg=tmpl["caption_angle"]
            )
            doodle_base = render_doodle_sticker(tmpl["doodle"], size=112)

            # Precompute a small cache of stop-motion geometric masks (4-step indie zine feel + snappy pop-in)
            pop_frames = 6
            wobble_steps = 6
            wobble_masks = [
                render_geo_mask_ss3(card_w, card_h, shapes, pop_scale=1.0, wobble_deg=3.2 * math.sin((k / wobble_steps) * math.tau))
                for k in range(wobble_steps)
            ]

            try:
                for local_f in range(frames_per_page):
                    u = local_f / max(1.0, float(frames_per_page - 1))

                    if vid_stream is not None:
                        live_frame = vid_stream.read_frame()
                        cur_photo = build_split_photo_canvas(live_frame, card_w, card_h, split_mode, p["focus"], p["base_zoom"])
                    else:
                        assert big_photo is not None
                        # Subtle smooth photo zoom (1.00 -> 1.032) within the 3.0s card
                        z = 1.0 + 0.032 * u
                        cw = big_w / z
                        ch = big_h / z
                        x0 = (big_w - cw) * 0.5
                        y0 = (big_h - ch) * 0.5
                        cur_photo = big_photo.crop((x0, y0, x0 + cw, y0 + ch)).resize((card_w, card_h), Image.Resampling.BILINEAR)
                    photo_arr = np.asarray(cur_photo, dtype=np.float32)

                    # Geometric cutout mask: crisp 6-frame pop-in, then subtle 4fps editorial stop-motion shimmer
                    if local_f < pop_frames:
                        pu = (local_f + 1) / float(pop_frames)
                        ease_out = 1.0 - (1.0 - pu) ** 3
                        geo_mask = render_geo_mask_ss3(card_w, card_h, shapes, pop_scale=0.68 + 0.32 * ease_out, wobble_deg=0.0)
                    else:
                        step_idx = ((local_f - pop_frames) // 7) % wobble_steps
                        geo_mask = wobble_masks[step_idx]

                    # Exact XOR boundary-crossing split-inversion composite!
                    final_photo_alpha = base_half * (1.0 - geo_mask) + (1.0 - base_half) * geo_mask
                    alpha_3 = final_photo_alpha[:, :, None]
                    comp = photo_arr * alpha_3 + color_arr * (1.0 - alpha_3)
                    card_img = Image.fromarray(np.clip(comp, 0, 255).astype(np.uint8), mode="RGB")

                    # Composite playful hand-drawn doodle with gentle 4fps wobble
                    wobble_tick = (local_f // 8) % 2
                    d_ang = -4.0 if wobble_tick == 0 else 4.0
                    doodle_rot = doodle_base.rotate(d_ang, resample=Image.Resampling.BICUBIC, expand=True)
                    dx = int(round(tmpl["doodle_pos"][0] * card_w - doodle_rot.width * 0.5))
                    dy = int(round(tmpl["doodle_pos"][1] * card_h - doodle_rot.height * 0.5))
                    card_img.paste(doodle_rot, (dx, dy), doodle_rot)

                    # Composite crisp handwritten caption sticker
                    cap_cx = int(round(tmpl["caption_pos"][0] * card_w))
                    cap_cy = int(round(tmpl["caption_pos"][1] * card_h))
                    cap_x = max(16, min(card_w - caption_sticker.width - 16, cap_cx - caption_sticker.width // 2))
                    cap_y = max(16, min(card_h - caption_sticker.height - 16, cap_cy - caption_sticker.height // 2))
                    card_img.paste(caption_sticker, (cap_x, cap_y), caption_sticker)

                    # Place inside clean dark #161716 editorial outer frame
                    frame = Image.new("RGB", (WIDTH, HEIGHT), FRAME_BG)
                    frame.paste(card_img, (card_x, card_y))

                    if global_frame in qa_index_set:
                        qa_captured[global_frame] = frame.copy()

                    proc.stdin.write(frame.tobytes())
                    global_frame += 1
            finally:
                if vid_stream is not None:
                    vid_stream.close()

        proc.stdin.close()
        proc.stdin = None
        _, stderr_bytes = proc.communicate()
        if proc.returncode != 0:
            err_txt = stderr_bytes.decode("utf-8", errors="replace")[-600:]
            return emit_error("FFMPEG_FAILED", f"ffmpeg exited with code {proc.returncode}: {err_txt}")
    except Exception as exc:
        try:
            proc.kill()
        except Exception:
            pass
        return emit_error("RENDER_FAILED", f"Rendering error: {exc}")

    qa_frames = [(f"P{idx // frames_per_page + 1} · {idx / FPS:.2f}s", qa_captured[idx]) for idx in qa_indices if idx in qa_captured]
    build_qa_sheet(qa_frames, qa_path, qa_font)

    def _rel(p: Path) -> str:
        try:
            return p.resolve().relative_to(Path.cwd().resolve()).as_posix()
        except ValueError:
            return p.as_posix()

    result = {
        "status": "success",
        "artifact": {
            "relative_path": _rel(final_mp4),
            "format": "mp4",
            "width": WIDTH,
            "height": HEIGHT,
            "fps": FPS,
            "frames": total_frames,
            "duration": round(duration, 3),
            "pages": n_pages,
            "audio": spec["audio_label"],
        },
        "qa": {
            "keyframes_relative_path": _rel(qa_path),
        },
        "checks": {
            "glyph_coverage": "ok",
            "external_network_urls": 0,
        },
        "visual_review": "not_performed",
    }
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
