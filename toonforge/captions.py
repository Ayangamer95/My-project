"""Animated word-by-word captions as an ASS subtitle file (burned in by ffmpeg/libass)."""

from __future__ import annotations

import re
from pathlib import Path

from .config import settings
from .models import SeriesBible, Timeline


def _ts(t: float) -> str:
    t = max(t, 0)
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def _ass_color(hex_color: str, alpha: int = 0) -> str:
    h = hex_color.lstrip("#").ljust(6, "0")
    r, g, b = h[0:2], h[2:4], h[4:6]
    return f"&H{alpha:02X}{b}{g}{r}".upper()


def _darken(hex_color: str, k: float = 0.45) -> str:
    h = hex_color.lstrip("#").ljust(6, "0")
    return "#" + "".join(f"{int(int(h[i:i + 2], 16) * k):02X}" for i in (0, 2, 4))


def _clean(word: str) -> str:
    return re.sub(r"[{}\\]", "", word)


def _groups(words, max_words: int):
    group = []
    for w in words:
        group.append(w)
        if len(group) >= max_words or re.search(r"[.!?,;:]$", w.text):
            yield group
            group = []
    if group:
        yield group


def build(bible: SeriesBible, timeline: Timeline, hook: str, outro: str, out: Path, style: str | None = None) -> Path:
    style = style or settings.caption_style
    W, H = timeline.width, timeline.height
    vertical = H > W
    size = int(H * (0.05 if vertical else 0.07))
    margin_v = int(H * (0.28 if vertical else 0.07))
    outline = max(3, size // 11)
    font = settings.caption_font
    accent = _ass_color(bible.palette.accent)
    highlight = _ass_color("#FFE14D")
    colors = {c.id: c.body_color for c in bible.characters}

    lines = [
        "[Script Info]",
        "ScriptType: v4.00+",
        f"PlayResX: {W}",
        f"PlayResY: {H}",
        "WrapStyle: 0",
        "ScaledBorderAndShadow: yes",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
        "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, "
        "MarginR, MarginV, Encoding",
        f"Style: Cap,{font},{size},&H00FFFFFF,{highlight},&H00101010,&H96000000,-1,0,0,0,100,100,1,0,1,{outline},"
        f"{max(2, outline // 2)},2,{int(W * 0.08)},{int(W * 0.08)},{margin_v},1",
        f"Style: Hook,{font},{int(size * 1.45)},{highlight},&H00FFFFFF,&H00101010,&H96000000,-1,0,0,0,100,100,2,0,1,"
        f"{int(outline * 1.4)},{outline},8,{int(W * 0.06)},{int(W * 0.06)},{int(H * (0.14 if vertical else 0.08))},1",
        f"Style: Outro,{font},{int(size * 1.1)},&H00FFFFFF,&H00FFFFFF,{accent},&H96000000,-1,0,0,0,100,100,1,0,1,"
        f"{outline},{outline // 2},8,{int(W * 0.06)},{int(W * 0.06)},{int(H * (0.12 if vertical else 0.07))},1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]

    # Hook title: slams in, wobbles, fades out
    if hook:
        lines.append(
            f"Dialogue: 2,{_ts(0.05)},{_ts(2.6)},Hook,,0,0,0,,"
            r"{\fad(0,250)\fscx40\fscy40\t(0,180,\fscx115\fscy115)\t(180,320,\fscx100\fscy100)\frz-3\t(320,2400,\frz2)}"
            + _clean(hook.upper())
        )

    max_words = 3 if vertical else 5
    for ts in timeline.scenes:
        for tb in ts.beats:
            if not tb.words:
                continue
            base = ts.start + tb.start
            ol = _ass_color(_darken(colors.get(tb.beat.speaker, "#222222")))
            emph = {e.lower().strip(".,!?") for e in tb.beat.emphasis_words}
            groups = list(_groups(tb.words, max_words))
            for gi, g in enumerate(groups):
                g_start = base + g[0].start
                g_end = base + (groups[gi + 1][0].start if gi + 1 < len(groups) else g[-1].end + 0.25)
                if style == "minimal":
                    text = " ".join(_clean(w.text) for w in g)
                    lines.append(f"Dialogue: 1,{_ts(g_start)},{_ts(g_end)},Cap,,0,0,0,,{{\\3c{ol}}}{text}")
                    continue
                if style == "karaoke":
                    parts = [f"{{\\k{max(1, int((w.end - w.start) * 100))}}}{_clean(w.text)}" for w in g]
                    lines.append(f"Dialogue: 1,{_ts(g_start)},{_ts(g_end)},Cap,,0,0,0,,{{\\3c{ol}}}" + " ".join(parts))
                    continue
                # "pop": one event per active word; active word is highlighted and bounces
                for wi, w in enumerate(g):
                    w_start = base + w.start if wi else g_start
                    w_end = base + g[wi + 1].start if wi + 1 < len(g) else g_end
                    if w_end <= w_start:
                        continue
                    words_txt = []
                    for wj, other in enumerate(g):
                        token = _clean(other.text.upper())
                        is_emph = other.text.lower().strip(".,!?") in emph
                        if wj == wi:
                            color = accent if is_emph else highlight
                            scale = 125 if is_emph else 112
                            words_txt.append(
                                f"{{\\c{color}\\fscx{scale - 15}\\fscy{scale - 15}\\t(0,90,\\fscx{scale}\\fscy{scale})}}"
                                f"{token}{{\\c&H00FFFFFF&\\fscx100\\fscy100}}"
                            )
                        else:
                            words_txt.append(token)
                    pop = r"\fscx85\fscy85\t(0,70,\fscx100\fscy100)" if wi == 0 else ""
                    lines.append(
                        f"Dialogue: 1,{_ts(w_start)},{_ts(w_end)},Cap,,0,0,0,,{{\\3c{ol}{pop}}}" + " ".join(words_txt)
                    )

    if outro:
        end = timeline.total + timeline.transition
        lines.append(
            f"Dialogue: 3,{_ts(max(0, end - 2.4))},{_ts(end)},Outro,,0,0,0,,"
            r"{\fad(150,0)\fscx60\fscy60\t(0,200,\fscx100\fscy100)}" + _clean(outro)
        )
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out
