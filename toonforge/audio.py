"""Sound design: synthesized SFX, background music (yours or generated), voice ducking, loudness."""

from __future__ import annotations

import os
import random
import subprocess
from pathlib import Path

from .config import settings
from .models import Timeline

# ffmpeg lavfi recipes, so the tool works with zero downloaded assets.
SFX_RECIPES = {
    "pop": "aevalsrc='0.8*sin(2*PI*(500+5000*t)*t)*exp(-28*t)':s=48000:d=0.15",
    "boing": "aevalsrc='0.7*sin(2*PI*(180+90*sin(2*PI*11*t))*t)*exp(-3.5*t)':s=48000:d=0.8",
    "ding": "aevalsrc='0.5*(sin(2*PI*1320*t)+0.5*sin(2*PI*2640*t)+0.25*sin(2*PI*3960*t))*exp(-4*t)':s=48000:d=1.2",
    "thud": "aevalsrc='0.9*sin(2*PI*(110-70*t)*t)*exp(-11*t)':s=48000:d=0.4",
    "whoosh": "anoisesrc=d=0.55:c=pink:r=48000:a=0.6,bandpass=f=1400:w=1800,afade=t=in:d=0.25,afade=t=out:st=0.25:d=0.3",
    "drumroll": "anoisesrc=d=1.3:c=white:r=48000:a=0.35,lowpass=f=2500,tremolo=f=28:d=0.9,afade=t=in:d=0.6,afade=t=out:st=1.0:d=0.3",
    "record_scratch": "aevalsrc='0.6*sin(2*PI*(900*sin(2*PI*2.6*t)+40)*t)*(1-t/0.45)':s=48000:d=0.45,highpass=f=300",
}


def _ff(args: list[str], cwd: Path | None = None) -> None:
    subprocess.run([settings.ffmpeg_bin, "-y", "-v", "error", *args], check=True, cwd=cwd)


def sfx_file(name: str, cache: Path) -> Path | None:
    """User sounds in $TOONFORGE_SFX_DIR/<name>.(wav|mp3) override the synthesized ones."""
    custom = os.getenv("TOONFORGE_SFX_DIR")
    if custom:
        for ext in ("wav", "mp3", "ogg"):
            p = Path(custom) / f"{name}.{ext}"
            if p.exists():
                return p
    if name not in SFX_RECIPES:
        return None
    cache.mkdir(parents=True, exist_ok=True)
    out = cache / f"{name}.wav"
    if not out.exists():
        _ff(["-f", "lavfi", "-i", SFX_RECIPES[name], "-ac", "1", str(out)])
    return out


def generated_music(duration: float, out: Path, seed: int) -> Path:
    """A gentle, royalty-free plucked chord loop (used when you don't supply music)."""
    rng = random.Random(seed)
    progressions = [
        [(261.6, 329.6, 392.0), (220.0, 261.6, 329.6), (174.6, 220.0, 261.6), (196.0, 246.9, 293.7)],
        [(293.7, 349.2, 440.0), (233.1, 293.7, 349.2), (261.6, 329.6, 392.0), (220.0, 277.2, 329.6)],
        [(329.6, 415.3, 493.9), (277.2, 329.6, 415.3), (220.0, 277.2, 329.6), (246.9, 311.1, 370.0)],
    ]
    chords = rng.choice(progressions)
    bar = rng.choice([2.0, 2.4])
    step = bar / 4

    def pick(i: int) -> str:
        # nested if() selecting the note of the current chord
        expr = str(chords[3][i])
        for k in (2, 1, 0):
            expr = f"if(eq(mod(floor(t/{bar}),4),{k}),{chords[k][i]},{expr})"
        return expr

    env = f"exp(-3.2*mod(t,{step}))"
    voices = "+".join(f"sin(2*PI*{pick(i)}*t)" for i in range(3))
    bass = f"0.6*sin(2*PI*({pick(0)})/2*t)*exp(-1.5*mod(t,{bar / 2}))"
    expr = f"0.12*({voices})*{env}+0.18*{bass}"
    _ff(["-f", "lavfi", "-i", f"aevalsrc='{expr}':s=48000:d={duration + 1:.2f}",
         "-af", "lowpass=f=3200,aecho=0.8:0.6:180:0.25,volume=0.9", "-ac", "2", str(out)])
    return out


def pick_music(duration: float, work: Path, seed: int) -> Path:
    if settings.music_dir and settings.music_dir.exists():
        tracks = sorted(p for p in settings.music_dir.iterdir() if p.suffix.lower() in (".mp3", ".wav", ".m4a", ".ogg"))
        if tracks:
            return random.Random(seed).choice(tracks)
    return generated_music(duration, work / "music_generated.wav", seed)


def mix(timeline: Timeline, work: Path, seed: int, music: bool = True) -> Path:
    """Voices + SFX at their timeline positions, music ducked under the voices, -14 LUFS (YouTube)."""
    out = work / "mix.wav"
    total = timeline.total + timeline.transition + 0.1
    inputs: list[str] = []
    voice_labels, sfx_labels, filters = [], [], []
    for ts in timeline.scenes:
        for tb in ts.beats:
            at = ts.start + tb.start
            if tb.audio:
                idx = len(inputs) // 2
                inputs += ["-i", tb.audio]
                ms = int(at * 1000)
                filters.append(f"[{idx}:a]aformat=sample_rates=48000:channel_layouts=stereo,adelay={ms}|{ms}[v{idx}]")
                voice_labels.append(f"[v{idx}]")
            if tb.beat.sfx != "none":
                path = sfx_file(tb.beat.sfx, work / "sfx")
                if path:
                    idx = len(inputs) // 2
                    inputs += ["-i", str(path)]
                    # land the hit just after the line starts (or right before for a whoosh)
                    ms = int(max(0, at + (-0.15 if tb.beat.sfx == "whoosh" else 0.05)) * 1000)
                    filters.append(
                        f"[{idx}:a]aformat=sample_rates=48000:channel_layouts=stereo,volume=0.55,adelay={ms}|{ms}[s{idx}]"
                    )
                    sfx_labels.append(f"[s{idx}]")
    nv = len(voice_labels)
    filters.append(f"{''.join(voice_labels)}amix=inputs={nv}:normalize=0:dropout_transition=0,apad=whole_dur={total:.2f}[voice]")
    fg_parts = ["[voice]"]
    if sfx_labels:
        filters.append(f"{''.join(sfx_labels)}amix=inputs={len(sfx_labels)}:normalize=0,apad=whole_dur={total:.2f}[sfx]")
        fg_parts.append("[sfx]")
    if music:
        track = pick_music(total, work, seed)
        idx = len(inputs) // 2
        inputs += ["-stream_loop", "-1", "-i", str(track)]
        filters.append("[voice]asplit=2[vmain][vkey]")
        fg_parts[0] = "[vmain]"
        filters.append(
            f"[{idx}:a]aformat=sample_rates=48000:channel_layouts=stereo,volume=0.22,atrim=0:{total:.2f},"
            f"afade=t=in:d=0.8,afade=t=out:st={max(0, total - 1.5):.2f}:d=1.5[mus]"
        )
        filters.append("[mus][vkey]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=350[ducked]")
        fg_parts.append("[ducked]")
    filters.append(
        f"{''.join(fg_parts)}amix=inputs={len(fg_parts)}:normalize=0,atrim=0:{total:.2f},"
        "loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[out]"
    )
    script = work / "audio_filter.txt"
    script.write_text(";\n".join(filters))
    _ff([*inputs, "-filter_complex_script", str(script), "-map", "[out]", "-ac", "2", "-ar", "48000", str(out)])
    return out
