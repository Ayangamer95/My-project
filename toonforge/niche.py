"""Find viral animated-content niches: YouTube stats (optional) + Claude web research."""

from __future__ import annotations

import datetime as dt
import json
from statistics import median

from . import llm
from .config import settings
from .models import NicheReport

SEED_QUERIES = [
    "animated story shorts", "3d animation shorts", "animated comedy skit", "would you rather animation",
    "animated facts explained", "cartoon funny moments", "animated horror story", "what if animation",
    "animated life lessons", "animated kids story", "animated history", "brainrot animation",
]

SYSTEM = (
    "You are a YouTube growth strategist who specialises in faceless animated channels. "
    "You are precise about evidence: you separate what the data shows from what you infer, "
    "and you never invent view counts or channel names."
)


def youtube_signals(days: int = 30, per_query: int = 15) -> list[dict]:
    """Recent top videos per seed query, with views/day and channel size (needs YOUTUBE_API_KEY)."""
    if not settings.youtube_api_key:
        return []
    from googleapiclient.discovery import build

    yt = build("youtube", "v3", developerKey=settings.youtube_api_key, cache_discovery=False)
    after = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    out = []
    for query in SEED_QUERIES:
        search = yt.search().list(
            q=query, part="id", type="video", order="viewCount", publishedAfter=after, maxResults=per_query
        ).execute()
        ids = [item["id"]["videoId"] for item in search.get("items", [])]
        if not ids:
            continue
        videos = yt.videos().list(id=",".join(ids), part="snippet,statistics,contentDetails").execute()["items"]
        channel_ids = list({v["snippet"]["channelId"] for v in videos})
        subs = {}
        for i in range(0, len(channel_ids), 50):
            for ch in yt.channels().list(id=",".join(channel_ids[i : i + 50]), part="statistics").execute()["items"]:
                subs[ch["id"]] = int(ch["statistics"].get("subscriberCount", 0) or 0)
        rows = []
        now = dt.datetime.now(dt.timezone.utc)
        for v in videos:
            published = dt.datetime.fromisoformat(v["snippet"]["publishedAt"].replace("Z", "+00:00"))
            age_days = max((now - published).total_seconds() / 86400, 0.5)
            views = int(v["statistics"].get("viewCount", 0))
            rows.append(
                {
                    "title": v["snippet"]["title"],
                    "channel": v["snippet"]["channelTitle"],
                    "channel_subs": subs.get(v["snippet"]["channelId"], 0),
                    "views": views,
                    "views_per_day": round(views / age_days),
                    "duration": v["contentDetails"]["duration"],
                }
            )
        rows.sort(key=lambda r: r["views_per_day"], reverse=True)
        small = [r for r in rows if r["channel_subs"] < 100_000]
        out.append(
            {
                "query": query,
                "median_views_per_day": round(median(r["views_per_day"] for r in rows)),
                "small_channel_hits": len([r for r in small if r["views"] > 100_000]),
                "top_videos": rows[:5],
            }
        )
    return out


def find_niches(interest: str = "", count: int = 6) -> NicheReport:
    today = dt.date.today().isoformat()
    signals = youtube_signals()
    data_block = (
        f"Live YouTube Data API stats (last 30 days, top videos per query):\n```json\n{json.dumps(signals, indent=1)}\n```"
        if signals
        else "No YouTube API data is available this run; rely on web research."
    )
    focus = f"The creator is especially interested in: {interest}\n" if interest else ""
    notes = llm.research(
        f"Today is {today}. Research which ANIMATED YouTube niches are going viral right now (Shorts and long-form) "
        "and which ones a brand-new faceless channel could break into with simple stylised 3D characters made in "
        "Blender (cute bean/blob characters, comedic dialogue, narration, animated captions).\n"
        f"{focus}{data_block}\n\n"
        "Search the web for recent trend reports, breakout channels, and formats. Write detailed findings: for each "
        "promising niche give the evidence (channels, example videos, approximate views and dates when you found them), "
        "competition level, audience, and monetisation potential. Note which findings are from the data vs. inferred.",
        system=SYSTEM,
    )
    return llm.structured(
        f"Here are research notes on viral animated YouTube niches as of {today}:\n\n{notes}\n\n"
        f"Turn this into exactly {count} distinct niche options a solo creator could launch as an animated series "
        "made with simple stylised 3D characters. Rank them best first. Favour niches with strong recent demand "
        "and room for a new channel. Keep evidence lines factual and taken from the notes.",
        NicheReport,
        system=SYSTEM,
    )
