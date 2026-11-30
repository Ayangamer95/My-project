"""Drive Blender in the background: one process per scene, frames -> mp4 clip."""

from __future__ import annotations

import json
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from rich.console import Console

from .config import settings
from .models import SeriesBible, Timeline

SCENE_SCRIPT = Path(__file__).with_name("blender_scene.py")
console = Console()


def _job(bible: SeriesBible, timeline: Timeline, index: int, out_dir: Path, style: str) -> dict:
    scene = timeline.scenes[index]
    return {
        "scene": json.loads(scene.model_dump_json()),
        "characters": [json.loads(c.model_dump_json()) for c in bible.characters],
        "palette": bible.palette.model_dump(),
        "fps": timeline.fps,
        "width": timeline.width,
        "height": timeline.height,
        "samples": settings.render_samples,
        "tail": timeline.transition + 0.05,
        "out_dir": str(out_dir.resolve()),
        "seed": 1000 + index,
        "style": style,
    }


def _blender(job: dict, job_file: Path, log: Path) -> None:
    job_file.write_text(json.dumps(job))
    cmd = [settings.blender_bin, "-b", "--factory-startup", "-noaudio", "-P", str(SCENE_SCRIPT), "--", str(job_file)]
    with log.open("w") as fh:
        proc = subprocess.run(cmd, stdout=fh, stderr=subprocess.STDOUT)
    if proc.returncode != 0:
        tail = "\n".join(log.read_text().splitlines()[-25:])
        raise RuntimeError(f"Blender failed (see {log}):\n{tail}")


def render_scene(bible: SeriesBible, timeline: Timeline, index: int, work: Path, style: str = "toon") -> Path:
    clip = work / f"scene_{index:02d}.mp4"
    if clip.exists():
        return clip
    frames = work / f"frames_{index:02d}"
    if frames.exists():
        shutil.rmtree(frames)
    frames.mkdir(parents=True)
    job = _job(bible, timeline, index, frames, style)
    _blender(job, work / f"scene_{index:02d}.job.json", work / f"scene_{index:02d}.log")
    subprocess.run(
        [settings.ffmpeg_bin, "-y", "-v", "error", "-framerate", str(timeline.fps), "-i", str(frames / "frame_%04d.png"),
         "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p", str(clip)],
        check=True,
    )
    shutil.rmtree(frames)
    return clip


def render_all(bible: SeriesBible, timeline: Timeline, work: Path, style: str = "toon") -> list[Path]:
    work.mkdir(parents=True, exist_ok=True)
    n = len(timeline.scenes)

    def one(i: int) -> Path:
        console.print(f"  [cyan]rendering scene {i + 1}/{n}[/] ({timeline.scenes[i].duration:.1f}s)")
        return render_scene(bible, timeline, i, work, style)

    with ThreadPoolExecutor(max_workers=max(1, settings.render_workers)) as pool:
        return list(pool.map(one, range(n)))


def render_still(bible: SeriesBible, timeline: Timeline, index: int, out: Path, style: str = "toon") -> Path:
    """Render one full-resolution frame from a scene (used for the thumbnail)."""
    scene = timeline.scenes[index]
    # Pick the punchiest beat: prefer surprised/excited/angry lines, near the middle of the line
    beats = scene.beats
    pick = next((b for b in beats if b.beat.emotion in ("surprised", "excited", "angry", "scared")), beats[len(beats) // 2])
    frame = int((pick.start + pick.duration * 0.45) * timeline.fps) + 1
    job = _job(bible, timeline, index, out.parent, style)
    if bible.format == "shorts":  # thumbnails are always 16:9 for long, 9:16 for shorts
        job["width"], job["height"] = 1080, 1920
    else:
        job["width"], job["height"] = 1920, 1080
    job["samples"] = 64
    job["still_frame"] = frame
    job["still_path"] = str(out.resolve())
    _blender(job, out.with_suffix(".job.json"), out.with_suffix(".log"))
    return out
