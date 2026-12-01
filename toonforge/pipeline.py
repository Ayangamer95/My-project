"""Episode production: script -> voices -> Blender render -> edit -> thumbnail -> (upload).

Every step writes its output into the episode folder and is skipped when that output
already exists, so an interrupted run resumes where it stopped.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from rich.console import Console

from . import audio, captions, editor, render, thumbnail, voice
from .config import settings
from .models import EpisodeScript, NicheOption, SeriesBible, Timeline

console = Console()


class Series:
    def __init__(self, root: Path):
        self.root = root

    @classmethod
    def create(cls, bible: SeriesBible, niche: NicheOption | None = None) -> "Series":
        root = settings.projects_dir / bible.slug
        if root.exists():
            i = 2
            while (settings.projects_dir / f"{bible.slug}-{i}").exists():
                i += 1
            bible.slug = f"{bible.slug}-{i}"
            root = settings.projects_dir / bible.slug
        root.mkdir(parents=True)
        (root / "series.json").write_text(bible.model_dump_json(indent=2))
        if niche:
            (root / "niche.json").write_text(niche.model_dump_json(indent=2))
        return cls(root)

    @classmethod
    def load(cls, slug: str) -> "Series":
        root = settings.projects_dir / slug
        if not (root / "series.json").exists():
            raise FileNotFoundError(f"No series '{slug}' in {settings.projects_dir}/")
        return cls(root)

    @property
    def style(self) -> str:
        f = self.root / "settings.json"
        return json.loads(f.read_text()).get("style", "toon") if f.exists() else "toon"

    def set_style(self, style: str) -> None:
        (self.root / "settings.json").write_text(json.dumps({"style": style}))

    def kit_slug(self, number: int) -> str:
        return f"{self.root.name}-ep{number:03d}"

    @property
    def bible(self) -> SeriesBible:
        return SeriesBible.model_validate_json((self.root / "series.json").read_text())

    def episode_dir(self, number: int) -> Path:
        return self.root / "episodes" / f"ep{number:03d}"

    def episodes(self) -> list[int]:
        d = self.root / "episodes"
        return sorted(int(p.name[2:]) for p in d.glob("ep*") if (p / "script.json").exists()) if d.exists() else []

    def next_number(self) -> int:
        eps = self.episodes()
        return (eps[-1] + 1) if eps else 1

    def history(self) -> list[dict]:
        out = []
        for n in self.episodes():
            s = self.raw_script(n)
            out.append({"episode": n, "title": s["episode_title"], "summary": s["summary"]})
        return out

    def raw_script(self, number: int) -> dict:
        return json.loads((self.episode_dir(number) / "script.json").read_text())

    def script(self, number: int) -> EpisodeScript:
        return EpisodeScript.model_validate_json((self.episode_dir(number) / "script.json").read_text())

    def save_script(self, number: int, script) -> None:
        d = self.episode_dir(number)
        d.mkdir(parents=True, exist_ok=True)
        (d / "script.json").write_text(script.model_dump_json(indent=2))


def produce(series: Series, number: int, *, style: str = "toon", force: bool = False) -> dict[str, Path]:
    """Turn an approved script into a finished video + thumbnail."""
    bible, script = series.bible, series.script(number)
    d = series.episode_dir(number)
    if force:
        for name in ("audio", "render", "timeline.json", "mix.wav", "captions.ass", "episode.mp4", "thumbnail.jpg"):
            p = d / name
            shutil.rmtree(p) if p.is_dir() else p.unlink(missing_ok=True)

    tl_path = d / "timeline.json"
    if tl_path.exists():
        timeline = Timeline.model_validate_json(tl_path.read_text())
    else:
        console.print("[bold]1/5[/] Recording voices…")
        timeline = voice.synthesize(bible, script, d / "audio")
        tl_path.write_text(timeline.model_dump_json())
    console.print(f"     episode runtime: [bold]{timeline.total:.1f}s[/] across {len(timeline.scenes)} scenes")

    console.print(f"[bold]2/5[/] Animating & rendering in Blender ({settings.quality} quality)…")
    clips = render.render_all(bible, timeline, d / "render", style)

    console.print("[bold]3/5[/] Sound design (voices, SFX, music ducking, loudness)…")
    mix = d / "mix.wav"
    if not mix.exists():
        audio.mix(timeline, d, seed=number)

    console.print("[bold]4/5[/] Editing (transitions + animated captions)…")
    next_tag = "Follow for Part 2!" if bible.format == "shorts" else "Subscribe for the next episode!"
    cap = captions.build(bible, timeline, script.hook_text, next_tag, d / "captions.ass")
    video = d / "episode.mp4"
    if not video.exists():
        editor.assemble(clips, timeline, mix, cap, video, seed=number)

    console.print("[bold]5/5[/] Thumbnail…")
    thumb = d / "thumbnail.jpg"
    if not thumb.exists():
        still = render.render_still(bible, timeline, script.thumbnail_scene, d / "render" / "thumb_still.png", style)
        thumbnail.compose(still, script.thumbnail_text, bible.palette.accent, thumb, bible.format == "shorts")
    return {"video": video, "thumbnail": thumb}


def produce_story(series: Series, number: int, *, review: bool = True) -> dict[str, Path]:
    """Roblox-style story short via the bundled story kit."""
    from . import storykit
    from .storykit import StoryScript

    storykit.ensure_ready()
    story = StoryScript.model_validate(series.raw_script(number))
    slug = series.kit_slug(number)
    d = series.episode_dir(number)
    console.print("[bold]1/5[/] Voice (speed-up, silence cut, word timing)…")
    st = storykit.make_voice(slug, story.narration)
    console.print(f"     {st['words']} words · {st['seconds']}s · {st['wpm']} wpm · {st['first15']} words in first 15s")
    console.print("[bold]2/5[/] Writing the shots (Blender code) and test-building every shot…")
    storykit.write_shots(slug, story)
    problems = storykit.check_shots(slug)
    if problems:
        storykit.repair_shots(slug, problems)
    if review and not (storykit.video_dir(slug) / "out" / "final.mp4").exists():
        console.print("[bold]3/5[/] Preview + visual check…")
        storykit.visual_review(slug)
    console.print("[bold]4/5[/] Final render + finish (SFX, music, captions)…")
    music = audio.pick_music(st["seconds"] + 2, d, seed=number)
    final = storykit.render_and_finish(slug, music)
    video = d / "episode.mp4"
    if not video.exists():
        shutil.copyfile(final, video)
    console.print("[bold]5/5[/] Thumbnail…")
    thumb = d / "thumbnail.jpg"
    if not thumb.exists():
        still = storykit.thumbnail_still(slug, d / "thumb_still.png")
        thumbnail.compose(still, story.thumbnail_text, series.bible.palette.accent, thumb, True)
    return {"video": video, "thumbnail": thumb}


def upload_episode(series: Series, number: int, *, privacy: str = "private", publish_at: str | None = None) -> dict:
    from . import uploader

    bible, script = series.bible, series.raw_script(number)
    d = series.episode_dir(number)
    done = d / "upload.json"
    if done.exists():
        return json.loads(done.read_text())
    result = uploader.upload(
        d / "episode.mp4",
        title=script["youtube_title"],
        description=f"{script['description']}\n\n{bible.title} · Episode {number}",
        tags=script["tags"],
        thumbnail=d / "thumbnail.jpg",
        privacy=privacy,
        publish_at=publish_at,
        playlist=(bible.title, bible.channel_description),
        shorts=bible.format == "shorts" or series.style == "roblox",
    )
    uploader.save_result(result, done)
    return result
