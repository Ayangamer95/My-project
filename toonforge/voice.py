"""Voices (edge-tts, free neural TTS with word timings) and the episode timeline."""

from __future__ import annotations

import array
import asyncio
import json
import math
import os
import shutil
import subprocess
from pathlib import Path

from .config import settings
from .models import EpisodeScript, SeriesBible, TimedBeat, TimedScene, Timeline, Word

SCENE_LEAD_IN = 0.35  # seconds of silence before the first line of a scene
BEAT_GAP = 0.18  # breathing room after each line
LONG_ACTIONS = {"jump": 0.35, "fall": 0.5, "spin": 0.3, "walk_out": 0.6, "dance": 0.4}
TRANSITION = 0.35
TTS_MODE = os.getenv("TOONFORGE_TTS", "auto")  # auto | elevenlabs | edge | espeak | silent
_warned: set[str] = set()


def _run(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, check=True, capture_output=True)


async def _edge_tts(text: str, voice: str, rate: str, pitch: str, mp3: Path) -> list[Word]:
    import edge_tts

    proxy = os.getenv("HTTPS_PROXY") or os.getenv("https_proxy")
    comm = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch, boundary="WordBoundary", proxy=proxy)
    words: list[Word] = []
    with mp3.open("wb") as f:
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                start = chunk["offset"] / 1e7
                words.append(Word(text=chunk["text"], start=start, end=start + chunk["duration"] / 1e7))
    return words


def _speak(text: str, voice: str, rate: str, pitch: str, wav: Path, eleven_voice: str | None = None) -> list[Word]:
    """Synthesize one line to a 48 kHz mono wav and return word timings."""
    mode = TTS_MODE
    if eleven_voice and mode in ("auto", "elevenlabs") and "elevenlabs" not in _warned:
        from . import elevenlabs

        mp3 = wav.with_suffix(".mp3")
        try:
            speed = 1.0 + int(rate.replace("%", "").replace("+", "") or 0) / 100
            words = elevenlabs.tts(text, eleven_voice, mp3, speed)
            _run([settings.ffmpeg_bin, "-y", "-v", "error", "-i", str(mp3), "-ar", "48000", "-ac", "1", str(wav)])
            mp3.unlink(missing_ok=True)
            return words or _spread_words(text, _duration(wav))
        except Exception as exc:
            if mode == "elevenlabs":
                raise
            _warned.add("elevenlabs")
            print(f"  ! ElevenLabs unavailable ({exc}); falling back to free voices")
    if mode == "auto" and "edge" in _warned:
        mode = "espeak" if shutil.which("espeak-ng") else "silent"
    if mode in ("auto", "edge"):
        mp3 = wav.with_suffix(".mp3")
        try:
            words = asyncio.run(_edge_tts(text, voice, rate, pitch, mp3))
            _run([settings.ffmpeg_bin, "-y", "-v", "error", "-i", str(mp3), "-ar", "48000", "-ac", "1", str(wav)])
            mp3.unlink(missing_ok=True)
            return words or _spread_words(text, _duration(wav))
        except Exception as exc:  # network blocked, service change, ...
            if mode == "edge":
                raise
            if "edge" not in _warned:
                _warned.add("edge")
                print(f"  ! edge-tts unavailable ({type(exc).__name__}); falling back to espeak-ng/silent voices")
            mode = "espeak" if shutil.which("espeak-ng") else "silent"
    if mode == "espeak":
        female = any(n in voice for n in ("Ana", "Aria", "Ava", "Emma", "Jenny", "Michelle", "Sonia", "Maisie", "Natasha"))
        raw = wav.with_suffix(".raw.wav")
        base_pitch = 70 if female else 40
        shift = int(pitch.replace("Hz", "").replace("+", "") or 0)
        speed = 165 + int(rate.replace("%", "").replace("+", "") or 0) * 2
        _run(["espeak-ng", "-v", "en-us+f3" if female else "en-us+m3", "-p", str(max(0, min(99, base_pitch + shift))),
              "-s", str(speed), "-w", str(raw), text])
        _run([settings.ffmpeg_bin, "-y", "-v", "error", "-i", str(raw), "-ar", "48000", "-ac", "1", str(wav)])
        raw.unlink(missing_ok=True)
        return _spread_words(text, _duration(wav))
    words = _fake_words(text)
    _run([settings.ffmpeg_bin, "-y", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono",
          "-t", f"{words[-1].end + 0.1:.3f}", str(wav)])
    return words


def _spread_words(text: str, duration: float) -> list[Word]:
    """Approximate word timings across a clip, weighted by word length."""
    tokens = text.split()
    weights = [len(w) + 2 for w in tokens]
    total, t, out = sum(weights), 0.05, []
    span = max(duration - 0.1, 0.2)
    for w, wt in zip(tokens, weights):
        d = span * wt / total
        out.append(Word(text=w, start=t, end=t + d * 0.92))
        t += d
    return out


def _is_silent(wav: Path) -> bool:
    return max(mouth_envelope(wav, 10) or [0]) == 0


def _fake_words(text: str) -> list[Word]:
    t, words = 0.0, []
    for w in text.split():
        d = 0.12 + 0.055 * len(w)
        words.append(Word(text=w, start=t, end=t + d))
        t += d + 0.04
    return words


def _duration(path: Path) -> float:
    out = subprocess.run(
        [settings.ffmpeg_bin.replace("ffmpeg", "ffprobe"), "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(path)], capture_output=True, text=True, check=True,
    ).stdout.strip()
    return float(out)


def mouth_envelope(wav: Path, fps: int) -> list[float]:
    """Per-frame mouth openness (0..1) from the loudness of the voice track."""
    rate = 16000
    pcm = subprocess.run(
        [settings.ffmpeg_bin, "-v", "error", "-i", str(wav), "-ac", "1", "-ar", str(rate), "-f", "s16le", "-"],
        capture_output=True, check=True,
    ).stdout
    samples = array.array("h", pcm)
    hop = rate // fps
    rms = []
    for i in range(0, len(samples), hop):
        window = samples[i : i + hop]
        rms.append(math.sqrt(sum(s * s for s in window) / max(len(window), 1)) if window else 0.0)
    peak = max(rms) if rms and max(rms) > 0 else 1.0
    env, prev = [], 0.0
    for v in rms:
        x = min(1.0, (v / peak) * 1.4)
        x = 0.0 if x < 0.12 else x
        prev = prev * 0.35 + x * 0.65  # smooth so the jaw doesn't jitter
        env.append(round(prev, 3))
    return env


def synthesize(bible: SeriesBible, script: EpisodeScript, out_dir: Path) -> Timeline:
    out_dir.mkdir(parents=True, exist_ok=True)
    chars = {c.id: c for c in bible.characters}
    eleven = None
    if TTS_MODE in ("auto", "elevenlabs") and os.getenv("ELEVENLABS_API_KEY"):
        from . import elevenlabs

        eleven = elevenlabs.voice_map(bible, settings.projects_dir / bible.slug)
    width, height = settings.resolution(bible.format)
    fps = settings.fps
    scenes: list[TimedScene] = []
    clock = 0.0
    for si, scene in enumerate(script.scenes):
        cursor = SCENE_LEAD_IN
        beats: list[TimedBeat] = []
        for bi, beat in enumerate(scene.beats):
            c = chars.get(beat.speaker)
            voice = c.voice if c else bible.narrator_voice
            rate = c.voice_rate if c else "+0%"
            pitch = c.voice_pitch if c else "+0Hz"
            wav = out_dir / f"s{si:02d}_b{bi:02d}.wav"
            words_file = wav.with_suffix(".words.json")
            if wav.exists() and words_file.exists():
                words = [Word(**w) for w in json.loads(words_file.read_text())]
            else:
                ev = eleven.get(beat.speaker if c else "narrator") if eleven else None
                words = _speak(beat.text, voice, rate, pitch, wav, ev)
            words_file.write_text(json.dumps([w.model_dump() for w in words]))
            dur = _duration(wav)
            mouth = mouth_envelope(wav, fps) if not _is_silent(wav) else _fake_mouth(words, fps)
            hold = BEAT_GAP + max(LONG_ACTIONS.get(beat.action, 0), LONG_ACTIONS.get(beat.reaction, 0))
            beats.append(TimedBeat(beat=beat, audio=str(wav), start=cursor, duration=dur + hold, words=words, mouth=mouth))
            cursor += dur + hold
        scene_dur = cursor + 0.25
        scenes.append(TimedScene(index=si, scene=scene, start=clock, duration=scene_dur, beats=beats))
        clock += scene_dur
    return Timeline(fps=fps, width=width, height=height, transition=TRANSITION, total=clock, scenes=scenes)


def _fake_mouth(words: list[Word], fps: int) -> list[float]:
    n = int((words[-1].end + 0.2) * fps) if words else 0
    env = [0.0] * n
    for w in words:
        for f in range(int(w.start * fps), min(n, int(w.end * fps))):
            env[f] = 0.4 + 0.5 * abs(math.sin(f * 1.7))
    return env
