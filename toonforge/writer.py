"""Series bible and episode scripts, written by Claude."""

from __future__ import annotations

import json
import re
from typing import get_args

from . import llm
from .models import Action, EpisodeScript, Location, NicheOption, Prop, SeriesBible, Shot

SYSTEM = (
    "You are the head writer and director of a hit animated YouTube series. You write tight, funny, "
    "emotionally clear scripts with a scroll-stopping hook in the first two seconds, escalating beats, "
    "and a payoff or cliffhanger that makes viewers watch the next episode. Lines are short and speakable. "
    "Your characters are simple stylised 3D toys, so you express everything through dialogue, emotion, "
    "body actions, camera shots and sound effects. Content is original and advertiser-friendly."
)


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:48] or "series"


def create_bible(niche: NicheOption, notes: str = "") -> SeriesBible:
    bible = llm.structured(
        "Create the series bible for a new animated YouTube series in this niche:\n"
        f"```json\n{niche.model_dump_json(indent=1)}\n```\n"
        f"{'Creator notes: ' + notes if notes else ''}\n\n"
        "Design 2-4 memorable characters with contrasting personalities, distinct silhouettes (shape + height + "
        "accessory), distinct voices, and bold readable colours. Use a cohesive palette. Choose the format that "
        "best suits the niche.",
        SeriesBible,
        system=SYSTEM,
    )
    bible.slug = _slug(bible.slug or bible.title)
    return bible


def write_episode(bible: SeriesBible, number: int, previous: list[dict], premise: str = "", notes: str = "") -> EpisodeScript:
    seconds = bible.target_episode_seconds
    # ~2.6 spoken words per second, so this controls runtime
    words = int(seconds * 2.6)
    history = json.dumps(previous[-8:], indent=1) if previous else "This is the first episode."
    ids = [c.id for c in bible.characters]
    script = llm.structured(
        f"Series bible:\n```json\n{bible.model_dump_json(indent=1)}\n```\n\n"
        f"Previous episodes (for continuity, don't repeat them):\n{history}\n\n"
        f"Write episode {number}. {'Premise: ' + premise if premise else 'Pick the strongest unused premise.'}\n"
        f"{'Director notes: ' + notes if notes else ''}\n\n"
        "Rules:\n"
        f"- Target runtime about {seconds}s: roughly {words} spoken words in total.\n"
        f"- {'2-4' if bible.format == 'shorts' else '4-8'} scenes, each with 3-10 beats. The first beat is the hook.\n"
        f"- Speakers must be one of {ids} or 'narrator'. Every speaker except the narrator must be placed in the scene.\n"
        "- Use different positions for characters in the same scene.\n"
        f"- Locations available: {list(get_args(Location))}. Props available: {list(get_args(Prop))} (pick 2-6).\n"
        f"- Vary shots ({list(get_args(Shot))}) like a real editor: closeups for punchlines, wide for setups.\n"
        f"- Actions ({list(get_args(Action))}) should match the line. Use sfx sparingly to punctuate jokes.\n"
        "- Write numbers as words so they are spoken naturally. No stage directions inside 'text'.\n"
        "- End with a payoff and a reason to watch the next episode.",
        EpisodeScript,
        system=SYSTEM,
    )
    _sanitize(script, bible)
    return script


def _sanitize(script: EpisodeScript, bible: SeriesBible) -> None:
    """Repair small inconsistencies so the renderer never crashes."""
    valid = {c.id for c in bible.characters}
    positions = ["center", "left", "right", "far_left", "far_right"]
    for scene in script.scenes:
        scene.characters = [p for p in scene.characters if p.character_id in valid]
        placed = {p.character_id for p in scene.characters}
        for beat in scene.beats:
            if beat.speaker != "narrator" and beat.speaker not in valid:
                beat.speaker = "narrator"
            for cid in (beat.speaker, beat.reactor):
                if cid and cid in valid and cid not in placed:
                    from .models import Placement

                    scene.characters.append(Placement(character_id=cid, position="center"))
                    placed.add(cid)
            if beat.reactor and beat.reactor not in placed:
                beat.reactor = None
        used: set[str] = set()
        for p in scene.characters:
            if p.position in used:
                p.position = next(pos for pos in positions if pos not in used)  # type: ignore[assignment]
            used.add(p.position)
        scene.beats = [b for b in scene.beats if b.text.strip()]
    script.scenes = [s for s in script.scenes if s.beats]
    script.thumbnail_scene = min(max(script.thumbnail_scene, 0), len(script.scenes) - 1)
