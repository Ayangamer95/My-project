# ToonForge: an auto-animated YouTube series maker

ToonForge finds animated niches that are going viral, lets **you** pick one, and then makes the series for you:
it writes the episodes, voices the characters, animates them in **Blender**, edits the video with animated
captions, sound effects and music, and uploads it to **YouTube**.

```
 ┌──────────────┐   ┌─────────────┐   ┌──────────────┐   ┌──────────────┐   ┌──────────────┐   ┌─────────┐
 │ Niche finder │ → │ YOU pick 1  │ → │ Series bible │ → │ Episode      │ → │ Voices +     │ → │ Blender │
 │ YouTube data │   │ (or type    │   │ characters,  │   │ script       │   │ word timings │   │ render  │
 │ + web search │   │  your own)  │   │ palette      │   │ (you approve)│   │ + lip-sync   │   │ (EEVEE) │
 └──────────────┘   └─────────────┘   └──────────────┘   └──────────────┘   └──────────────┘   └────┬────┘
                                                                                                    ↓
                      ┌──────────────┐   ┌──────────────┐   ┌───────────────────────────────────────────┐
                      │ YouTube      │ ← │ Thumbnail    │ ← │ Edit: transitions, animated captions,     │
                      │ upload (asks)│   │ still + text │   │ SFX, music ducked under voices, -14 LUFS  │
                      └──────────────┘   └──────────────┘   └───────────────────────────────────────────┘
```

## What it does

| Stage | How |
|---|---|
| **Viral niche research** | Claude (`claude-opus-5-5`) searches the web for current trends. With a `YOUTUBE_API_KEY` it also pulls the last 30 days of top videos per seed query: views/day, small channels breaking out, and so on. It then gives you about 6 ranked options with evidence, competition level and a virality score. |
| **You choose** | Pick a number, research again with a new focus, or type your own idea. |
| **Series bible** | 2–4 characters (shape, colours, accessory, voice, catchphrase), palette, tone, recurring gags, episode ideas. You can keep it or ask for a redo with notes. |
| **Episode script** | A hook in the first 2 seconds, scenes, lines, emotions, actions, camera shots and SFX. It remembers earlier episodes for continuity. You approve it or ask for a rewrite. |
| **Voices** | **ElevenLabs** when `ELEVENLABS_API_KEY` is set (word timings from its alignment data; set each character's voice in `projects/<series>/voices.json`). Otherwise free Microsoft neural voices through `edge-tts`. Each character has their own voice. |
| **Animation (Blender)** | A procedural 3D world (12 locations, 27 prop types, time of day, sky), toon-shaded characters with outlines, **lip-sync from the voice volume**, blinking, eyebrow and mouth emotions, 13 actions (jump, wave, spin, dance, fall, facepalm, walk in/out…), characters turning to look at whoever is talking, and 9 camera shots (closeup, dolly-in, orbit, whip-pan…). |
| **Editing** | Scene transitions, **animated word-by-word captions** (pop, karaoke or minimal) with the active word highlighted, emphasis words and outlines coloured per speaker, a hook title and an outro call to action. SFX are built in. Music is your own folder or a generated royalty-free loop, ducked under the voices and normalised to YouTube's -14 LUFS. |
| **Thumbnail** | A high-quality still of the most dramatic moment, with bold outlined text. |
| **Upload** | YouTube Data API v3 with OAuth: resumable upload, thumbnail, a playlist per series, scheduling, and `#shorts` for Shorts. It is **private by default** and asks before uploading. |

Every step saves its output to `projects/<series>/episodes/epNNN/`. If a run stops, run the same command again and it picks up where it left off.

## Setup

1. **Python 3.10+**, **Blender 4.x** (https://www.blender.org/download) and **ffmpeg**
   (built with libass, which is standard). If Blender isn't on your `PATH`, set `BLENDER_BIN`.
2. Install the Python packages:
   ```bash
   pip install -r requirements.txt
   ```
3. Copy `.env.example` to `.env` and add your `ANTHROPIC_API_KEY`.
   Optionally add `YOUTUBE_API_KEY` (a free key from Google Cloud) for live trend stats.
4. **For uploading:**
   1. In [Google Cloud Console](https://console.cloud.google.com/), create a project and enable **YouTube Data API v3**.
   2. Under *APIs & Services → OAuth consent screen*, add yourself as a test user.
   3. Under *Credentials*, create an **OAuth client ID** of type **Desktop app** and download it as `client_secret.json` into this folder.
   4. The first upload opens your browser once so you can authorise your channel.
   5. Custom thumbnails need a phone-verified channel.
5. (Optional) Install a bold font such as **Montserrat ExtraBold** or **Komika**, or drop `.ttf` files into `assets/fonts/`.

## Use it

```bash
# Test your setup first: renders the bundled sample episode with no API keys
python -m toonforge --quality preview demo

# The full flow: find viral niches → you pick → series + characters → episode 1
python -m toonforge start
python -m toonforge start --interest "space facts for kids"

# More episodes of a series (it asks before writing, producing and uploading)
python -m toonforge episode bloop-and-zig
python -m toonforge episode bloop-and-zig --premise "they adopt a robot dog" --upload

# A week of daily Shorts, scheduled for 5pm UTC, without prompts
python -m toonforge episode bloop-and-zig --count 7 --upload --yes \
    --privacy public --schedule 2026-12-01T17:00:00Z --every-hours 24

# Other commands
python -m toonforge niches --interest "horror"   # only show niche options
python -m toonforge list                         # your series and episodes
python -m toonforge produce bloop-and-zig 3 --force   # re-render an episode
python -m toonforge upload bloop-and-zig 3 --privacy public
```

Global flags: `--quality preview|final` and `--style toon|soft` (cel-shaded, or a softer Pixar-like look).

## Roblox-style story shorts (bundled Story Kit)

`python -m toonforge start --roblox` makes a second kind of series: blocky Roblox-style story Shorts
("I sneezed in class and teleported into a plane!" / "In this world, every time you sneeze, you teleport").
It runs on the **Roblox Story Kit** in `storykit/`, with its characters, sets, faces, 40+ sound effects
and a playbook of pacing rules taken from popular videos. ToonForge adds niche research, episode memory,
voices, automatic shot writing and repair, and the YouTube upload.

| Step | What happens |
|---|---|
| Niches → series | Same as above, steered to "In this world, X makes you Y" story ideas. |
| Story | Claude writes a 300–400 word first-person narration that follows the playbook (hook, rule, examples, "But", escalation, "Then I noticed something", payoff). You approve it or ask for a rewrite. |
| Voice | ElevenLabs narrator (falls back to free voices). The kit speeds it up, cuts silences and lands on 258 wpm. ElevenLabs' word timings are used directly, so the 1.5 GB Whisper model isn't needed. |
| Shots | Claude writes `shots.py` (Blender code, ~50–70 fast cuts keyed to word positions) from the kit's API and its worked example. Every shot is test-built in Blender, and any errors go back to Claude to fix (up to 3 rounds). |
| Visual check | Previews of every shot go on a contact sheet. Claude looks at it and fixes hidden faces, blocked lenses or cameras stuck inside walls. Skip this with `--no-review`. |
| Render + finish | Full render, then the kit mixes SFX on every cue, adds ducked music and one-word captions. The result is copied to the episode folder with a thumbnail and uploaded like the other style. |

Needs **Blender 5.x** (5.2 tested). Point `BLENDER_BIN` (or `BLENDER5_BIN`) at it. `pip install numpy`.
Optional: `ELEVENLABS_STORY_VOICE` (default: the kit's narrator voice) and `ELEVENLABS_STORY_MODEL`.

```bash
python -m toonforge start --roblox                       # niches → pick → series → episode 1
python -m toonforge episode <series> --premise "hiccups make you shrink"
```

Cost per episode: about 2,000 ElevenLabs credits, plus Claude for the story, shots and repairs (roughly $1–3).
Rendering takes about an hour for 70–90 s on a gaming-laptop GPU and is much slower without one.
The kit's two sample videos are in `storykit/videos/`. See `storykit/KIT_GUIDE.md` for the kit's own tools.

## Render speed

ToonForge uses EEVEE, Blender's real-time engine. With a GPU, a 45-second Short takes a few minutes.
Without a GPU (software OpenGL), expect several seconds per frame. Use `--quality preview` to iterate quickly.
`TOONFORGE_RENDER_WORKERS=2` renders two scenes at once if you have the VRAM.

## Cost

Each episode makes 2 Claude calls (series creation adds 1, niche research adds 2 with web search). At Claude Opus 5.5
prices that comes to roughly a few cents to a few tens of cents per episode. Voices, Blender, ffmpeg and the YouTube API are free.

## Notes on staying monetisable

- All content is original, and Claude is told to keep it advertiser-friendly.
- Uploads are flagged `containsSyntheticMedia` because the voices are AI-generated. This is YouTube's altered/synthetic content disclosure.
- Uploads default to **private**, so watch each episode before you make it public. Mass-producing low-effort,
  repetitive videos can fail YouTube's "reused/repetitious content" monetisation review, so keep the human
  approval step and give every episode a real story.
- The generated music bed is safe to use. If you use your own music, take it from royalty-free sources such as the YouTube Audio Library.

## Project layout

```
toonforge/
  cli.py            interactive commands
  niche.py          YouTube stats + Claude web research → ranked niche options
  writer.py         series bible + episode scripts (Claude structured outputs)
  llm.py            Claude API wrapper (structured outputs, web search, refusal fallback)
  voice.py          edge-tts voices, word timings, lip-sync envelopes, timeline
  blender_scene.py  runs inside Blender: world, characters, animation, camera, render
  render.py         drives Blender per scene → mp4 clips, thumbnail still
  audio.py          SFX synthesis, music, ducking, loudness
  captions.py       animated ASS captions
  editor.py         ffmpeg assembly with transitions
  thumbnail.py      thumbnail compositing
  uploader.py       YouTube upload, thumbnail, playlist, scheduling
  pipeline.py       resumable per-episode production
examples/           sample series + episode used by `demo`
```
