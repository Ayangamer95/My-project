"""Thumbnail: a high-quality Blender still + bold outlined text (Pillow)."""

from __future__ import annotations

import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

from .config import settings


def _font_path() -> str | None:
    for query in (settings.caption_font, "Montserrat:black", "Impact", "DejaVu Sans:bold"):
        try:
            path = subprocess.run(["fc-match", "-f", "%{file}", query], capture_output=True, text=True).stdout.strip()
            if path:
                return path
        except FileNotFoundError:
            break
    return None


def _font(size: int):
    path = _font_path()
    return ImageFont.truetype(path, size) if path else ImageFont.load_default()


def compose(still: Path, text: str, accent: str, out: Path, vertical: bool) -> Path:
    img = Image.open(still).convert("RGB")
    target = (1080, 1920) if vertical else (1280, 720)
    img = img.resize(target, Image.LANCZOS)
    img = ImageEnhance.Color(img).enhance(1.35)
    img = ImageEnhance.Contrast(img).enhance(1.12)
    # vignette
    w, h = img.size
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).ellipse((-w * 0.2, -h * 0.2, w * 1.2, h * 1.2), fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(min(w, h) * 0.12))
    img = Image.composite(img, Image.new("RGB", (w, h), (10, 10, 20)), mask)

    draw = ImageDraw.Draw(img)
    words = text.upper().split()
    # two lines max, sized to fit 90% of the width
    lines = [" ".join(words[: (len(words) + 1) // 2]), " ".join(words[(len(words) + 1) // 2 :])] if len(words) > 2 else [" ".join(words)]
    size = int(h * (0.11 if vertical else 0.2))
    while size > 20:
        font = _font(size)
        if all(draw.textlength(line, font=font) < w * 0.9 for line in lines):
            break
        size -= 4
    stroke = max(4, size // 9)
    y = int(h * (0.08 if vertical else 0.06))
    for i, line in enumerate(lines):
        tw = draw.textlength(line, font=font)
        fill = accent if i == len(lines) - 1 and len(lines) > 1 else "#FFE14D"
        draw.text(((w - tw) / 2 + stroke, y + stroke), line, font=font, fill="#000000", stroke_width=stroke,
                  stroke_fill="#000000")
        draw.text(((w - tw) / 2, y), line, font=font, fill=fill, stroke_width=stroke, stroke_fill="#111111")
        y += int(size * 1.08)
    img.save(out, "JPEG", quality=90)
    return out
