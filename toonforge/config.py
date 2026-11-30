"""Settings, read from environment variables (or a .env file in the working dir)."""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path


def _load_dotenv(path: Path = Path(".env")) -> None:
    if not path.exists():
        return
    for raw in path.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv()


@dataclass
class Settings:
    # Claude
    model: str = os.getenv("TOONFORGE_MODEL", "claude-opus-5-5")
    # Paths
    projects_dir: Path = Path(os.getenv("TOONFORGE_PROJECTS", "projects"))
    music_dir: Path | None = Path(os.environ["TOONFORGE_MUSIC_DIR"]) if os.getenv("TOONFORGE_MUSIC_DIR") else None
    blender_bin: str = os.getenv("BLENDER_BIN") or shutil.which("blender") or "blender"
    ffmpeg_bin: str = os.getenv("FFMPEG_BIN") or shutil.which("ffmpeg") or "ffmpeg"
    # Render quality: "preview" (fast, low res) or "final"
    quality: str = os.getenv("TOONFORGE_QUALITY", "final")
    fps: int = int(os.getenv("TOONFORGE_FPS", "24"))
    render_workers: int = int(os.getenv("TOONFORGE_RENDER_WORKERS", "1"))
    # Captions
    caption_font: str = os.getenv("TOONFORGE_CAPTION_FONT", "Montserrat ExtraBold")
    caption_style: str = os.getenv("TOONFORGE_CAPTION_STYLE", "pop")  # pop | karaoke | minimal
    # YouTube
    youtube_api_key: str | None = os.getenv("YOUTUBE_API_KEY")
    youtube_client_secret: Path = Path(os.getenv("YOUTUBE_CLIENT_SECRET", "client_secret.json"))
    youtube_token: Path = Path(os.getenv("YOUTUBE_TOKEN", "youtube_token.json"))
    extra: dict = field(default_factory=dict)

    def resolution(self, fmt: str) -> tuple[int, int]:
        """Output resolution for a format ("shorts" is 9:16, "long" is 16:9)."""
        if self.quality == "preview":
            return (540, 960) if fmt == "shorts" else (960, 540)
        return (1080, 1920) if fmt == "shorts" else (1920, 1080)

    @property
    def render_samples(self) -> int:
        return 8 if self.quality == "preview" else 32


settings = Settings()
