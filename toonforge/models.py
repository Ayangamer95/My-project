"""Data shapes shared by every stage. Claude fills these via structured outputs."""

from __future__ import annotations

from typing import List, Literal, Optional

from pydantic import BaseModel, Field

# --- Fixed vocabularies the Blender builder knows how to render -------------

VideoFormat = Literal["shorts", "long"]
Location = Literal[
    "park", "city", "room", "space", "forest", "desert", "beach", "office", "stage", "kitchen", "classroom", "castle"
]
TimeOfDay = Literal["morning", "day", "sunset", "night"]
BodyShape = Literal["bean", "cube", "blob", "tall", "round"]
Accessory = Literal["none", "hat", "glasses", "bowtie", "antenna", "crown", "headphones", "scarf"]
Position = Literal["far_left", "left", "center", "right", "far_right"]
Emotion = Literal["neutral", "happy", "sad", "angry", "surprised", "scared", "excited", "confused", "smug"]
Action = Literal[
    "idle", "talk", "jump", "wave", "spin", "shake", "walk_in", "walk_out", "fall", "dance", "point", "nod", "facepalm"
]
Shot = Literal["wide", "medium", "closeup", "two_shot", "dolly_in", "orbit", "low_angle", "high_angle", "whip_pan"]
Sfx = Literal["none", "pop", "whoosh", "boing", "ding", "thud", "drumroll", "record_scratch"]
Prop = Literal[
    "tree", "bush", "rock", "bench", "lamp_post", "building", "car", "couch", "table", "lamp", "desk", "computer",
    "cactus", "palm_tree", "planet", "rocket", "spotlight", "box", "pizza", "trophy", "sign", "tv", "bookshelf",
    "fridge", "chalkboard", "tower", "flag",
]

# Edge-TTS neural voices Claude may assign (free, word timings included).
VOICES = [
    "en-US-AndrewNeural", "en-US-BrianNeural", "en-US-ChristopherNeural", "en-US-EricNeural", "en-US-GuyNeural",
    "en-US-RogerNeural", "en-US-SteffanNeural", "en-US-AnaNeural", "en-US-AriaNeural", "en-US-AvaNeural",
    "en-US-EmmaNeural", "en-US-JennyNeural", "en-US-MichelleNeural", "en-GB-RyanNeural", "en-GB-SoniaNeural",
    "en-GB-MaisieNeural", "en-AU-WilliamNeural", "en-AU-NatashaNeural",
]
Voice = Literal[tuple(VOICES)]  # type: ignore[valid-type]


# --- Niche research ---------------------------------------------------------

class NicheOption(BaseModel):
    name: str = Field(description="Short niche name, e.g. 'Animated would-you-rather dilemmas'")
    pitch: str = Field(description="One or two sentences: what the series is")
    why_viral: str = Field(description="Why this is trending now, grounded in the research")
    evidence: List[str] = Field(description="Concrete signals: example channels/videos, view counts, trends")
    target_audience: str
    best_format: VideoFormat
    competition: Literal["low", "medium", "high"]
    virality_score: int = Field(description="1-10 estimate of breakout potential for a new channel")
    monetization_notes: str
    example_episode_hooks: List[str] = Field(description="3 example first-line hooks")


class NicheReport(BaseModel):
    summary: str
    options: List[NicheOption]


# --- Series bible -----------------------------------------------------------

class Character(BaseModel):
    id: str = Field(description="lowercase slug, unique, e.g. 'bloop'")
    name: str
    personality: str
    catchphrase: str
    voice: Voice
    voice_pitch: str = Field(description="edge-tts pitch offset such as '+0Hz', '+15Hz', '-10Hz'")
    voice_rate: str = Field(description="edge-tts rate offset such as '+0%', '+10%', '-5%'")
    shape: BodyShape
    height: float = Field(description="Relative height, 0.7 (tiny) to 1.4 (tall); 1.0 is normal")
    body_color: str = Field(description="Hex color like #FF6B6B")
    accent_color: str = Field(description="Hex color for accessory/details")
    accessory: Accessory


class Palette(BaseModel):
    sky_top: str
    sky_bottom: str
    ground: str
    accent: str


class SeriesBible(BaseModel):
    title: str
    slug: str = Field(description="lowercase-kebab-case folder name")
    logline: str
    niche: str
    format: VideoFormat
    tone: str
    target_episode_seconds: int = Field(description="Shorts: 30-58. Long-form: 120-480.")
    palette: Palette
    narrator_voice: Voice
    characters: List[Character] = Field(description="2-4 main characters")
    recurring_gags: List[str]
    episode_ideas: List[str] = Field(description="At least 8 episode premises")
    channel_description: str


# --- Episode script ---------------------------------------------------------

class Placement(BaseModel):
    character_id: str
    position: Position


class Beat(BaseModel):
    speaker: str = Field(description="A character id, or 'narrator'")
    text: str = Field(description="Spoken line. Short and punchy; one or two sentences.")
    emotion: Emotion
    action: Action = Field(description="What the speaker physically does during the line")
    reactor: Optional[str] = Field(default=None, description="Optional other character id who reacts")
    reaction: Action = Field(default="idle", description="What the reactor does")
    shot: Shot
    sfx: Sfx = "none"
    emphasis_words: List[str] = Field(default_factory=list, description="1-2 words to punch up in captions")


class Scene(BaseModel):
    location: Location
    time_of_day: TimeOfDay
    props: List[Prop]
    characters: List[Placement]
    beats: List[Beat]


class EpisodeScript(BaseModel):
    episode_title: str
    youtube_title: str = Field(description="Under 70 chars, curiosity-driven, no clickbait lies")
    description: str = Field(description="YouTube description, 2-4 short paragraphs plus hashtags")
    tags: List[str]
    hook_text: str = Field(description="2-6 word on-screen hook shown in the first seconds")
    thumbnail_text: str = Field(description="2-4 punchy words for the thumbnail")
    thumbnail_scene: int = Field(description="Index of the scene used for the thumbnail still")
    summary: str = Field(description="2-sentence summary used for continuity in later episodes")
    scenes: List[Scene]


# --- Timeline (built locally after voices are generated) --------------------

class Word(BaseModel):
    text: str
    start: float  # seconds, relative to the beat start
    end: float


class TimedBeat(BaseModel):
    beat: Beat
    audio: Optional[str]
    start: float  # seconds, relative to the scene start
    duration: float
    words: List[Word]
    mouth: List[float]  # per-frame mouth openness 0..1


class TimedScene(BaseModel):
    index: int
    scene: Scene
    start: float  # seconds, absolute
    duration: float
    beats: List[TimedBeat]


class Timeline(BaseModel):
    fps: int
    width: int
    height: int
    transition: float
    total: float
    scenes: List[TimedScene]
