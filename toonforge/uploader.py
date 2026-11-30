"""YouTube upload via the official YouTube Data API v3 (OAuth, resumable upload)."""

from __future__ import annotations

import json
from pathlib import Path

from rich.console import Console

from .config import settings

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube",  # thumbnails + playlists
]
console = Console()


def _service():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build

    creds = None
    if settings.youtube_token.exists():
        creds = Credentials.from_authorized_user_file(str(settings.youtube_token), SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not settings.youtube_client_secret.exists():
                raise FileNotFoundError(
                    f"Missing {settings.youtube_client_secret}. Create an OAuth 'Desktop app' client in Google Cloud "
                    "Console (YouTube Data API v3 enabled) and download its JSON there. See README."
                )
            flow = InstalledAppFlow.from_client_secrets_file(str(settings.youtube_client_secret), SCOPES)
            creds = flow.run_local_server(port=0, open_browser=True)
        settings.youtube_token.write_text(creds.to_json())
    return build("youtube", "v3", credentials=creds, cache_discovery=False)


def _playlist_id(yt, title: str, description: str, privacy: str) -> str:
    req = yt.playlists().list(part="snippet", mine=True, maxResults=50)
    while req is not None:
        resp = req.execute()
        for item in resp.get("items", []):
            if item["snippet"]["title"] == title:
                return item["id"]
        req = yt.playlists().list_next(req, resp)
    created = yt.playlists().insert(
        part="snippet,status",
        body={"snippet": {"title": title, "description": description[:5000]},
              "status": {"privacyStatus": "public" if privacy == "public" else privacy}},
    ).execute()
    return created["id"]


def upload(
    video: Path,
    *,
    title: str,
    description: str,
    tags: list[str],
    thumbnail: Path | None,
    privacy: str = "private",
    publish_at: str | None = None,
    playlist: tuple[str, str] | None = None,
    shorts: bool = False,
    made_for_kids: bool = False,
    category_id: str = "1",  # Film & Animation
) -> dict:
    from googleapiclient.errors import HttpError
    from googleapiclient.http import MediaFileUpload

    yt = _service()
    if shorts and "#shorts" not in description.lower():
        description = description.rstrip() + "\n\n#shorts"
    status = {
        "privacyStatus": "private" if publish_at else privacy,
        "selfDeclaredMadeForKids": made_for_kids,
        # YouTube policy: disclose realistic altered/synthetic media. These are obviously stylised
        # cartoons, but the voices are AI-generated, so we declare it to stay on the safe side.
        "containsSyntheticMedia": True,
    }
    if publish_at:
        status["publishAt"] = publish_at  # RFC 3339, e.g. 2026-12-01T17:00:00Z
    body = {
        "snippet": {
            "title": title[:100],
            "description": description[:5000],
            "tags": tags[:30],
            "categoryId": category_id,
            "defaultLanguage": "en",
            "defaultAudioLanguage": "en",
        },
        "status": status,
    }
    media = MediaFileUpload(str(video), mimetype="video/mp4", chunksize=8 * 1024 * 1024, resumable=True)
    request = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    response = None
    while response is None:
        progress, response = request.next_chunk(num_retries=5)
        if progress:
            console.print(f"  uploading… {int(progress.progress() * 100)}%")
    video_id = response["id"]
    result = {"video_id": video_id, "url": f"https://youtu.be/{video_id}", "privacy": status["privacyStatus"],
              "publish_at": publish_at}
    if thumbnail and thumbnail.exists():
        try:
            yt.thumbnails().set(videoId=video_id, media_body=MediaFileUpload(str(thumbnail))).execute()
        except HttpError as exc:  # custom thumbnails need a phone-verified channel
            console.print(f"  [yellow]thumbnail not set:[/] {exc.reason if hasattr(exc, 'reason') else exc}")
    if playlist:
        try:
            pid = _playlist_id(yt, playlist[0], playlist[1], privacy)
            yt.playlistItems().insert(
                part="snippet", body={"snippet": {"playlistId": pid, "resourceId": {"kind": "youtube#video", "videoId": video_id}}}
            ).execute()
            result["playlist_id"] = pid
        except HttpError as exc:
            console.print(f"  [yellow]playlist not updated:[/] {exc}")
    return result


def save_result(result: dict, path: Path) -> None:
    path.write_text(json.dumps(result, indent=2))
