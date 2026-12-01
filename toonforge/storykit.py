"""Roblox-style story shorts, built with the bundled Roblox Story Kit (repo folder `storykit/`).

Flow per episode:
  1. Claude writes the narration with the kit's playbook ("In this world, X makes you Y").
  2. Voice: ElevenLabs (or a free fallback) with word timings. The kit speeds it up, cuts
     silences and times every script word. ElevenLabs/edge timings replace Whisper.
  3. Claude writes `shots.py` (Blender code for ~50-70 fast shots keyed to word indices) using the
     kit's API and its worked example. Every shot is test-built in Blender, and errors go back to
     Claude to repair. Optionally Claude looks at a preview contact sheet and fixes bad framing.
  4. Final render, then the kit's finish step (SFX cues, ducked music, one-word captions).
"""

from __future__ import annotations

import asyncio
import base64
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import List

from pydantic import BaseModel, Field
from rich.console import Console

from . import llm
from .config import settings

STUDIO = Path(__file__).resolve().parent.parent / "storykit"
console = Console()

DEFAULT_VOICE = "TX3LPaxmHKxFdv7VOQHJ"  # Liam (premade, works on free plans); the kit used skghcThhrhzKre1Ny7M7
SPEED = 1.15
TARGET_WPM = 258


# ---------------------------------------------------------------- models

class StoryScript(BaseModel):
    episode_title: str
    youtube_title: str = Field(description="Under 70 chars, curiosity-driven")
    description: str = Field(description="YouTube description, 2 short paragraphs + hashtags incl. #shorts")
    tags: List[str]
    thumbnail_text: str = Field(description="2-4 punchy words")
    summary: str = Field(description="2-sentence summary for continuity")
    beat_notes: str = Field(description="One line: the formula beats this story uses (hook, rule, examples, pivot...)")
    narration: str = Field(description="The full first-person narration, 300-400 words, short sentences, paragraphs "
                                       "separated by newlines. No stage directions, no speaker names.")


class ShotFix(BaseModel):
    shot_id: int
    code: str = Field(description="The complete replacement: the @S(...) decorator line plus its def, nothing else")


class Repair(BaseModel):
    explanation: str
    helper_code: str = Field(description="New or changed top-level helper code to insert before the first shot, or ''")
    fixes: List[ShotFix]


class Review(BaseModel):
    ok: bool
    problems: List[str] = Field(description="Concrete per-shot problems, e.g. 'shot 14: camera inside the wall'")
    fixes: List[ShotFix]


# ---------------------------------------------------------------- setup

def _kit_python() -> str:
    return sys.executable


def blender_version(path: str) -> tuple[int, int] | None:
    try:
        out = subprocess.run([path, "-b", "--factory-startup", "--version"], capture_output=True, text=True,
                             timeout=120).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    m = re.search(r"Blender\s+(\d+)\.(\d+)", out)
    return (int(m.group(1)), int(m.group(2))) if m else None


def ensure_ready() -> None:
    """Write storykit/config.json (Blender path, voice) and check requirements."""
    cfg_path = STUDIO / "config.json"
    cfg = json.loads(cfg_path.read_text()) if cfg_path.exists() else {}
    blender = os.getenv("BLENDER5_BIN") or cfg.get("blender") or settings.blender_bin
    ver = blender_version(blender) if blender else None
    if not ver or ver < (5, 0):
        raise RuntimeError(
            f"The Roblox story style needs Blender 5.x (5.2 tested); found {ver or 'none'} at {blender!r}. "
            "Install Blender 5.2+ and set BLENDER_BIN (or BLENDER5_BIN) to it."
        )
    cfg["blender"] = blender
    cfg.setdefault("voice_id", os.getenv("ELEVENLABS_STORY_VOICE", DEFAULT_VOICE))
    cfg.setdefault("tts_model", os.getenv("ELEVENLABS_STORY_MODEL", "eleven_multilingual_v2"))
    cfg_path.write_text(json.dumps(cfg, indent=2))
    import importlib.util

    if importlib.util.find_spec("numpy") is None:
        raise RuntimeError("The story kit needs numpy: pip install numpy")


def _tool(*args: str, check: bool = True, quiet: bool = False) -> subprocess.CompletedProcess:
    proc = subprocess.run([_kit_python(), str(STUDIO / "tools" / args[0]), *args[1:]], cwd=STUDIO,
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    if not quiet and proc.stdout.strip():
        for line in proc.stdout.strip().splitlines()[-6:]:
            console.print(f"     [dim]{line}[/]")
    if check and proc.returncode != 0:
        raise RuntimeError(f"storykit {args[0]} failed:\n{(proc.stdout + proc.stderr)[-3000:]}")
    return proc


def video_dir(slug: str) -> Path:
    return STUDIO / "videos" / slug


# ---------------------------------------------------------------- writing

def _playbook() -> str:
    return (STUDIO / "PLAYBOOK.md").read_text(encoding="utf-8")


STORY_SYSTEM = (
    "You write viral first-person Roblox-style animated story shorts. You follow the playbook exactly: "
    "result-first hook, one impossible rule, society examples, a 'But' pivot, an escalation ladder with "
    "onomatopoeia and short shouted lines, 'Then I noticed something', payoff, 2-6 word button. "
    "Stories are original, family-friendly and advertiser-friendly: no real Roblox UI, logos, game names or "
    "copied plots.\n\n# PLAYBOOK\n"
)


def write_story(bible, number: int, previous: list[dict], premise: str = "", notes: str = "") -> StoryScript:
    history = json.dumps(previous[-10:], indent=1) if previous else "This is the first episode."
    return llm.structured(
        f"Series: {bible.title} — {bible.logline}\nTone: {bible.tone}\nIdeas bank: {bible.episode_ideas}\n"
        f"Previous episodes (don't repeat):\n{history}\n\n"
        f"Write episode {number}. {'Premise: ' + premise if premise else 'Pick the strongest unused idea.'}\n"
        f"{'Notes: ' + notes if notes else ''}\n"
        "Narrator is Eddie (13), first person, past tense. 300-400 words, 68-75 words land in the first 15 "
        "seconds at ~258 wpm. Write numbers as words. Prefer things the kit can stage: classrooms, a town with "
        "a school, sky/planes, space/moon, comedy club, flower shop, parking lot, TV room, hallway, cats, dogs, "
        "pigeons, cars, crowds, poofs/teleports, floating, confetti.",
        StoryScript,
        system=STORY_SYSTEM + _playbook(),
    )


# ---------------------------------------------------------------- voice

def _words_from_edge(text: str, mp3: Path) -> list[dict]:
    from .voice import _edge_tts

    words = asyncio.run(_edge_tts(text, os.getenv("TOONFORGE_STORY_EDGE_VOICE", "en-US-AnaNeural"), "+0%", "+5Hz", mp3))
    return [{"w": w.text, "s": round(w.start, 3), "e": round(w.end, 3)} for w in words]


def _words_from_eleven(text: str, voice_id: str, model: str, mp3: Path) -> list[dict]:
    from . import elevenlabs

    words = elevenlabs.tts(text, voice_id, mp3, model=model)
    return [{"w": w.text, "s": round(w.start, 3), "e": round(w.end, 3)} for w in words]


def make_voice(slug: str, narration: str) -> dict:
    """raw voice -> sped up -> silences cut -> tightened -> retimed to target wpm (kit tools)."""
    vd = video_dir(slug)
    adir = vd / "audio"
    adir.mkdir(parents=True, exist_ok=True)
    (vd / "script.txt").write_text(narration.strip() + "\n", encoding="utf-8")
    if (adir / "words.json").exists():
        return _stats(adir)
    cfg = json.loads((STUDIO / "config.json").read_text())
    raw = adir / "raw.mp3"
    heard = None
    if os.getenv("ELEVENLABS_API_KEY"):
        try:
            heard = _words_from_eleven(narration, cfg["voice_id"], cfg["tts_model"], raw)
            console.print("     voice: ElevenLabs")
        except Exception as exc:
            console.print(f"     [yellow]ElevenLabs failed ({exc}); trying free voice[/]")
    if heard is None:
        try:
            heard = _words_from_edge(narration, raw)
            console.print("     voice: edge-tts (free)")
        except Exception as exc:
            if not shutil.which("espeak-ng"):
                raise RuntimeError(f"No voice engine available: {exc}") from exc
            from .voice import _spread_words, _duration

            wav = adir / "raw_espeak.wav"
            subprocess.run(["espeak-ng", "-v", "en-us+m3", "-s", "175", "-w", str(wav), narration], check=True)
            subprocess.run([settings.ffmpeg_bin, "-y", "-v", "error", "-i", str(wav), str(raw)], check=True)
            heard = [{"w": w.text, "s": round(w.start, 3), "e": round(w.end, 3)}
                     for w in _spread_words(narration, _duration(raw))]
            console.print("     voice: espeak-ng (offline test voice)")
    fast = adir / "raw_fast.wav"
    subprocess.run([settings.ffmpeg_bin, "-y", "-v", "error", "-i", str(raw), "-af", f"atempo={SPEED}", "-ar", "48000",
                    "-ac", "1", str(fast)], check=True)
    # Pre-fill the kit's transcription cache so it never needs Whisper.
    stamp = [os.path.abspath(fast), os.path.getsize(fast), int(os.path.getmtime(fast))]
    scaled = [{"w": h["w"], "s": round(h["s"] / SPEED, 3), "e": round(h["e"] / SPEED, 3)} for h in heard]
    (adir / "whisper.json").write_text(json.dumps({"source": stamp, "words": scaled}))
    _tool("voice.py", "--video", slug, "--voice", str(fast))
    _tool("tighten.py", slug, "--max-gap", "0.45")
    _tool("retempo.py", slug, "--wpm", str(TARGET_WPM))
    return _stats(adir)


def _stats(adir: Path) -> dict:
    words = json.loads((adir / "words.json").read_text(encoding="utf-8"))
    dur = words[-1]["end"]
    return {"words": len(words), "seconds": round(dur, 1), "wpm": round(len(words) / dur * 60),
            "first15": sum(w["start"] < 15 for w in words)}


# ---------------------------------------------------------------- shots

def _api_reference() -> str:
    """Signatures + first docstring lines of the kit's Blender modules, plus the full story.py/shotkit.py."""
    parts = []
    for name in ("core", "chars", "acting", "world", "world2", "fx", "sets", "locs"):
        src = (STUDIO / "rbx" / f"{name}.py").read_text(encoding="utf-8")
        lines, out = src.splitlines(), []
        for i, line in enumerate(lines):
            if re.match(r"\s*(def|class) \w", line) and not re.match(r"\s*def _", line):
                sig = line.rstrip()
                j = i + 1
                while not sig.rstrip().endswith(":") and j < len(lines):
                    sig += " " + lines[j].strip()
                    j += 1
                doc = lines[j].strip() if j < len(lines) and lines[j].strip().startswith(('"""', "'''", "#")) else ""
                out.append(f"{sig} {doc}".rstrip())
            elif re.match(r"^[A-Z_]{2,}\s*=", line):
                out.append(line[:160])
        parts.append(f"## rbx/{name}.py\n" + "\n".join(out))
    for rel in ("rbx/story.py", "tools/shotkit.py"):
        parts.append(f"## {rel} (full)\n```python\n{(STUDIO / rel).read_text(encoding='utf-8')}\n```")
    guide = (STUDIO / "KIT_GUIDE.md").read_text(encoding="utf-8")
    toolkit = guide[guide.find("## Toolkit map"):]
    return toolkit + "\n\n" + "\n\n".join(parts)


def _shots_system() -> list[dict]:
    example = (STUDIO / "videos" / "sneeze_teleport" / "shots.py").read_text(encoding="utf-8")
    text = (
        "You are a Blender director writing `shots.py` files for the Roblox Story Kit. The file runs inside "
        "Blender 5.2 via the kit's renderer. Follow the playbook's shot grammar and camera rules exactly: "
        "50-60 cuts per minute, every noun on screen, reaction close-ups after surprises, every shot has camera "
        "motion, the hook is mid-action with crash zoom/whip, sfx() on every hit/whoosh/poof/reveal using "
        "only sounds in the pack. Use ONLY functions that exist in the API reference or that you define. "
        "Shots tile the word timeline with no gaps: shot k ends at the word index where shot k+1 starts; "
        "shot 1 starts at 0; the last shot ends with None. Respect every trap in the kit guide (cameras in "
        "open areas, props parented to heads, visibility keys a frame apart).\n\n"
        f"# PLAYBOOK\n{_playbook()}\n\n# KIT API\n{_api_reference()}\n\n"
        f"# SFX PACK\n{sorted(p.stem for p in (STUDIO / 'sfx').glob('*.wav'))}\n\n"
        f"# WORKED EXAMPLE (gold standard): videos/sneeze_teleport/shots.py\n```python\n{example}\n```"
    )
    return [{"type": "text", "text": text, "cache_control": {"type": "ephemeral"}}]


def _words_listing(slug: str) -> str:
    words = json.loads((video_dir(slug) / "audio" / "words.json").read_text(encoding="utf-8"))
    return "\n".join(f"{i}: {w['word']} @{w['start']:.2f}" for i, w in enumerate(words))


def _code_call(prompt: str) -> str:
    """Stream a long code answer (plain text) from Claude and return the python block."""
    with llm.client().beta.messages.stream(
        model=settings.model,
        max_tokens=96000,
        betas=llm._BETAS,
        fallbacks="default",
        system=_shots_system(),
        output_config={"effort": "high"},
        messages=[{"role": "user", "content": prompt}],
    ) as stream:
        msg = stream.get_final_message()
    if msg.stop_reason == "refusal":
        raise llm.ClaudeRefused(str(msg.stop_details))
    if msg.stop_reason == "max_tokens":
        raise RuntimeError("shots.py was cut off (max_tokens)")
    text = "".join(b.text for b in msg.content if b.type == "text")
    blocks = re.findall(r"```python\n(.*?)```", text, re.S)
    if not blocks:
        raise RuntimeError("Claude returned no python block for shots.py")
    return max(blocks, key=len)


def _structured_with_kit(prompt, schema, images: list[Path] | None = None):
    content: list = []
    for img in images or []:
        content.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                    "data": base64.standard_b64encode(img.read_bytes()).decode()}})
    content.append({"type": "text", "text": prompt})
    with llm.client().beta.messages.stream(
        model=settings.model, max_tokens=64000, betas=llm._BETAS, fallbacks="default", system=_shots_system(),
        output_config={"effort": "high"}, output_format=schema, messages=[{"role": "user", "content": content}],
    ) as stream:
        msg = stream.get_final_message()
    if msg.stop_reason == "refusal":
        raise llm.ClaudeRefused(str(msg.stop_details))
    return msg.parsed_output


def write_shots(slug: str, story: StoryScript) -> Path:
    path = video_dir(slug) / "shots.py"
    if path.exists():
        return path
    code = _code_call(
        f"Write videos/{slug}/shots.py for this story. Script words with start times (index: word @seconds):\n"
        f"{_words_listing(slug)}\n\nStory notes: {story.beat_notes}\n\n"
        "Start the file exactly like the example (imports, V = Video(__file__), story.bind(V)). Define any cast "
        "helpers or set helpers you need at the top, then the shots. Return the complete file in one ```python block."
    )
    path.write_text(code, encoding="utf-8")
    return path


def _replace_shots(code: str, fixes: list[ShotFix], helper_code: str = "") -> str:
    for fx in fixes:
        pat = re.compile(rf"^@S\({fx.shot_id},.*?(?=^@S\(|\Z)", re.S | re.M)
        new = fx.code.rstrip() + "\n\n\n"
        code = pat.sub(lambda _m: new, code, count=1) if pat.search(code) else code.rstrip() + "\n\n\n" + new
    if helper_code.strip():
        first = re.search(r"^@S\(", code, re.M)
        at = first.start() if first else len(code)
        code = code[:at] + helper_code.rstrip() + "\n\n\n" + code[at:]
    return code


def check_shots(slug: str) -> list[str]:
    """Build every shot without rendering (the kit's `cues` mode); return problems."""
    log = video_dir(slug) / "render_log_cues.txt"
    log.unlink(missing_ok=True)
    proc = _tool("blend.py", slug, "cues", check=False, quiet=True)
    out = proc.stdout + proc.stderr
    problems = []
    text = log.read_text(encoding="utf-8") if log.exists() else ""
    for m in re.finditer(r"shot (\d+) FAILED\n(.*?)(?=\nshot \d+ |\ncues:|\Z)", text, re.S):
        problems.append(f"shot {m.group(1)} FAILED:\n{m.group(2).strip()[-1500:]}")
    problems += [line for line in text.splitlines() if line.startswith("TIMELINE:")]
    if not text or ("Traceback" in out and "shot " not in text):
        problems.append("MODULE ERROR (the file fails before any shot is built):\n" + out[-2500:])
    return problems


def repair_shots(slug: str, problems: list[str], rounds: int = 3) -> None:
    path = video_dir(slug) / "shots.py"
    for r in range(rounds):
        if not problems:
            return
        console.print(f"     repairing {len(problems)} problem(s) (round {r + 1}/{rounds})…")
        code = path.read_text(encoding="utf-8")
        module_error = any(p.startswith("MODULE ERROR") for p in problems)
        if module_error:
            fixed = _code_call(
                f"This shots.py for videos/{slug} fails to load in Blender:\n```python\n{code}\n```\n\nErrors:\n"
                + "\n\n".join(problems) + "\n\nReturn the complete corrected file in one ```python block."
            )
            path.write_text(fixed, encoding="utf-8")
        else:
            rep = _structured_with_kit(
                f"shots.py for videos/{slug}:\n```python\n{code}\n```\n\nScript words:\n{_words_listing(slug)}\n\n"
                "Building these shots in Blender failed:\n" + "\n\n".join(problems)
                + "\n\nFix the root cause. Return full replacements for each broken shot (and helpers if needed).",
                Repair,
            )
            path.write_text(_replace_shots(code, rep.fixes, rep.helper_code), encoding="utf-8")
        problems = check_shots(slug)
    if problems:
        raise RuntimeError(f"shots.py still has problems after {rounds} repair rounds:\n" + "\n".join(problems)[:3000])


def visual_review(slug: str) -> None:
    """Render previews, build a contact sheet, let Claude look at it and fix broken framing."""
    _tool("blend.py", slug, "preview", "all", quiet=True)
    _tool("contact.py", slug, "all", "10", "full", quiet=True)
    sheet = video_dir(slug) / "full.jpg"
    if not sheet.exists():
        return
    code = (video_dir(slug) / "shots.py").read_text(encoding="utf-8")
    rev = _structured_with_kit(
        f"This is the preview contact sheet (middle frame of every shot, numbered) for videos/{slug}.\n"
        f"```python\n{code}\n```\nCheck every tile: subject framed, face visible, nothing blocking the lens, no "
        "blank single-colour tiles (camera inside a wall), the noun being said is on screen. If all good, ok=true "
        "and no fixes. Otherwise list problems and return replacement shots.",
        Review,
        images=[sheet],
    )
    if rev.ok or not rev.fixes:
        console.print("     preview review: looks good")
        return
    for p in rev.problems:
        console.print(f"     [yellow]fixing:[/] {p}")
    path = video_dir(slug) / "shots.py"
    path.write_text(_replace_shots(code, rev.fixes), encoding="utf-8")
    problems = check_shots(slug)
    if problems:
        repair_shots(slug, problems)


# ---------------------------------------------------------------- render + finish

def render_and_finish(slug: str, music: Path | None) -> Path:
    vd = video_dir(slug)
    out = vd / "out" / "final.mp4"
    if out.exists():
        return out
    _tool("blend.py", slug, "cues", quiet=True)
    console.print("     rendering every frame (slow; leave it running)…")
    proc = subprocess.run([_kit_python(), str(STUDIO / "tools" / "blend.py"), slug, "final"], cwd=STUDIO)
    if proc.returncode != 0:
        raise RuntimeError("final render failed; see storykit/videos/<slug>/render_log_final.txt")
    args = ["finish.py", slug]
    if music:
        args += ["--music", str(music.resolve())]
    else:
        args += ["--no-music"]
    _tool(*args)
    return out


def thumbnail_still(slug: str, out: Path) -> Path:
    src = video_dir(slug) / "out" / "final_nocaptions.mp4"
    subprocess.run([settings.ffmpeg_bin, "-y", "-v", "error", "-ss", "1.2", "-i", str(src), "-frames:v", "1", str(out)],
                   check=True)
    return out
