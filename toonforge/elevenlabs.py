"""ElevenLabs text-to-speech with word timings (used automatically when ELEVENLABS_API_KEY is set).

Voices: each character gets an ElevenLabs voice id. Defaults are picked from ElevenLabs' premade
voices by the character's edge-tts voice gender; override per series in
projects/<series>/voices.json, e.g. {"bloop": "<voice id>", "zig": "<voice id>", "narrator": "<voice id>"}.
The key is read from the environment / .env and never printed.
"""

from __future__ import annotations

import base64
import json
import os
import urllib.error
import urllib.request
from pathlib import Path

from .models import Word

API = "https://api.elevenlabs.io/v1"
MODEL = os.getenv("ELEVENLABS_MODEL", "eleven_multilingual_v2")

# ElevenLabs premade voices, usable on free plans (override per series with voices.json)
MALE = ["TX3LPaxmHKxFdv7VOQHJ", "N2lVS1w4EtoT3dr4eOWO", "IKne3meq5aSn9XLyUdCD", "bIHbv24MWmeRgasZH58o"]  # Liam, Callum, Charlie, Will
FEMALE = ["cgSgspJ2msm6clMCkdW9", "FGY2WhTYpPnrIDTdsKH5", "pFZP5JQG7iQjIQuC4Bku", "hpp4J3VqNfWAUOO0d1Us"]  # Jessica, Laura, Lily, Bella
NARRATOR = "JBFqnCBsd6RMkjVDRZzb"  # George
_FEMALE_EDGE = ("Ana", "Aria", "Ava", "Emma", "Jenny", "Michelle", "Sonia", "Maisie", "Natasha")


class ElevenLabsError(RuntimeError):
    pass


def api_key() -> str | None:
    return os.getenv("ELEVENLABS_API_KEY") or None


def voice_map(bible, series_root: Path | None) -> dict[str, str]:
    """character id (or 'narrator') -> ElevenLabs voice id."""
    mapping: dict[str, str] = {"narrator": os.getenv("ELEVENLABS_NARRATOR_VOICE", NARRATOR)}
    m = f = 0
    for c in bible.characters:
        if any(n in c.voice for n in _FEMALE_EDGE):
            mapping[c.id] = FEMALE[f % len(FEMALE)]
            f += 1
        else:
            mapping[c.id] = MALE[m % len(MALE)]
            m += 1
    if series_root and (series_root / "voices.json").exists():
        mapping.update(json.loads((series_root / "voices.json").read_text()))
    return mapping


def tts(text: str, voice_id: str, mp3: Path, speed: float = 1.0, model: str | None = None) -> list[Word]:
    """Generate speech and return word timings from ElevenLabs' character alignment."""
    key = api_key()
    if not key:
        raise ElevenLabsError("ELEVENLABS_API_KEY is not set")
    body = {
        "text": text,
        "model_id": model or MODEL,
        "voice_settings": {"stability": 0.4, "similarity_boost": 0.8, "style": 0.35, "speed": max(0.7, min(1.2, speed))},
    }
    req = urllib.request.Request(
        f"{API}/text-to-speech/{voice_id}/with-timestamps?output_format=mp3_44100_128",
        data=json.dumps(body).encode(),
        headers={"xi-api-key": key, "Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            data = json.loads(r.read())
    except urllib.error.HTTPError as e:
        msg = e.read().decode("utf-8", "replace")[:400]
        hint = {401: " (key rejected)", 402: " (out of credits)", 404: " (voice not in your account)"}.get(e.code, "")
        raise ElevenLabsError(f"ElevenLabs HTTP {e.code}{hint}: {msg}") from None
    mp3.write_bytes(base64.b64decode(data["audio_base64"]))
    al = data.get("alignment") or data.get("normalized_alignment") or {}
    return _words(al.get("characters", []), al.get("character_start_times_seconds", []),
                  al.get("character_end_times_seconds", []))


def _words(chars, starts, ends) -> list[Word]:
    words, cur, ws, we = [], "", None, 0.0
    for ch, s, e in zip(chars, starts, ends):
        if ch.isspace():
            if cur:
                words.append(Word(text=cur, start=ws, end=we))
            cur, ws = "", None
            continue
        if ws is None:
            ws = s
        cur += ch
        we = e
    if cur:
        words.append(Word(text=cur, start=ws, end=we))
    return words


def check() -> str:
    """Free call: confirms the key works and returns remaining characters."""
    req = urllib.request.Request(f"{API}/user/subscription", headers={"xi-api-key": api_key() or ""})
    with urllib.request.urlopen(req, timeout=30) as r:
        d = json.loads(r.read())
    return f"key ok · {d.get('tier')} · {d.get('character_count')}/{d.get('character_limit')} characters used"
