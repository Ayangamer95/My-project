"""Final edit: scene transitions, burned-in animated captions, mixed audio -> upload-ready MP4."""

from __future__ import annotations

import os
import random
import subprocess
from pathlib import Path

from .config import settings
from .models import Timeline

TRANSITIONS = ["fade", "slideleft", "circleopen", "smoothleft", "wipeleft", "radial", "slideup", "circlecrop"]


def assemble(clips: list[Path], timeline: Timeline, audio: Path, captions: Path, out: Path, seed: int = 0) -> Path:
    rng = random.Random(seed)
    T = timeline.transition
    inputs: list[str] = []
    for c in clips:
        inputs += ["-i", str(c.resolve())]
    inputs += ["-i", str(audio.resolve())]
    filters = []
    last = "[0:v]"
    offset = 0.0
    for i in range(1, len(clips)):
        offset += timeline.scenes[i - 1].duration
        label = f"[x{i}]"
        filters.append(f"{last}[{i}:v]xfade=transition={rng.choice(TRANSITIONS)}:duration={T}:offset={offset:.3f}{label}")
        last = label
    fonts = os.getenv("TOONFORGE_FONTS_DIR") or str(Path(__file__).resolve().parent.parent / "assets" / "fonts")
    sub = f"subtitles={captions.name}" + (f":fontsdir={fonts}" if Path(fonts).is_dir() else "")
    filters.append(f"{last}format=yuv420p,{sub}[v]")
    total = timeline.total + T
    cmd = [
        settings.ffmpeg_bin, "-y", "-v", "error", *inputs,
        "-filter_complex", ";".join(filters),
        "-map", "[v]", "-map", f"{len(clips)}:a",
        "-c:v", "libx264", "-preset", "slow" if settings.quality == "final" else "veryfast", "-crf", "18",
        "-profile:v", "high", "-pix_fmt", "yuv420p", "-r", str(timeline.fps),
        "-c:a", "aac", "-b:a", "192k", "-t", f"{total:.3f}", "-movflags", "+faststart", str(out.resolve()),
    ]
    # run from the captions folder so the subtitles filter needs no path escaping
    subprocess.run(cmd, check=True, cwd=captions.parent)
    return out
