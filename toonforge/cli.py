"""ToonForge command line.

  python -m toonforge start                  # find viral niches -> you pick -> series -> episode 1
  python -m toonforge episode <series>       # write + produce the next episode
  python -m toonforge demo                   # render the bundled sample (no API keys needed)
"""

from __future__ import annotations

import argparse
import datetime as dt
import shutil
import sys
from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.prompt import Confirm, Prompt
from rich.table import Table

from .config import settings

console = Console()
EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


# ------------------------------------------------------------------ display

def show_niches(report) -> None:
    console.print(Panel(report.summary, title="Trend summary", border_style="cyan"))
    table = Table(show_lines=True, title="Viral niche options")
    table.add_column("#", style="bold")
    table.add_column("Niche", style="bold magenta", max_width=26)
    table.add_column("Why it's hot", max_width=48)
    table.add_column("Format")
    table.add_column("Competition")
    table.add_column("Score", justify="center")
    for i, o in enumerate(report.options, 1):
        comp = {"low": "[green]low[/]", "medium": "[yellow]medium[/]", "high": "[red]high[/]"}[o.competition]
        table.add_row(str(i), f"{o.name}\n[dim]{o.pitch}[/]", o.why_viral, o.best_format, comp, f"{o.virality_score}/10")
    console.print(table)


def show_bible(b) -> None:
    console.print(Panel(f"[bold]{b.title}[/]  ({b.format})\n{b.logline}\n\n[dim]Tone:[/] {b.tone}",
                        title="Series", border_style="magenta"))
    t = Table(title="Cast")
    for col in ("Name", "Look", "Voice", "Personality", "Catchphrase"):
        t.add_column(col)
    for c in b.characters:
        t.add_row(f"[bold]{c.name}[/]", f"[{c.body_color}]●[/] {c.shape}, {c.accessory}", c.voice.split("-")[2],
                  c.personality, f"“{c.catchphrase}”")
    console.print(t)


def show_story(s) -> None:
    words = len(s.narration.split())
    console.print(Panel(f"[bold]{s.youtube_title}[/]\nThumbnail: {s.thumbnail_text}   [dim]{words} words · "
                        f"{s.beat_notes}[/]\n\n{s.narration}", title=s.episode_title, border_style="green"))


def show_script(s) -> None:
    console.print(Panel(f"[bold]{s.youtube_title}[/]\nHook: {s.hook_text}   Thumbnail: {s.thumbnail_text}",
                        title=s.episode_title, border_style="green"))
    for i, sc in enumerate(s.scenes, 1):
        console.print(f"[bold cyan]Scene {i}[/] — {sc.location}, {sc.time_of_day}  [dim]props: {', '.join(sc.props)}[/]")
        for b in sc.beats:
            extra = f" [dim]({b.emotion}, {b.action}, {b.shot}{', sfx ' + b.sfx if b.sfx != 'none' else ''})[/]"
            console.print(f"   [bold]{b.speaker}[/]: {b.text}{extra}")


# ------------------------------------------------------------------ flows

def pick_niche(interest: str):
    from . import niche as niche_mod
    from .models import NicheOption

    with console.status("Researching what's going viral right now (YouTube data + web search)…"):
        report = niche_mod.find_niches(interest)
    show_niches(report)
    while True:
        choice = Prompt.ask(f"Pick a niche [1-{len(report.options)}], [bold]r[/] to research again, or type your own idea")
        if choice.isdigit() and 1 <= int(choice) <= len(report.options):
            return report.options[int(choice) - 1]
        if choice.lower() == "r":
            return pick_niche(Prompt.ask("Any focus for the new search?", default=interest))
        if len(choice) > 3:
            return NicheOption(name=choice, pitch=choice, why_viral="Creator's own idea", evidence=[],
                               target_audience="general", best_format="shorts", competition="medium", virality_score=5,
                               monetization_notes="", example_episode_hooks=[])


ROBLOX_NOTES = (
    "This is a ROBLOX-STYLE STORY series made with blocky R6-style characters: 9:16 Shorts, 60-120s, narrated in "
    "first person by Eddie (13). Every episode is 'In this world, [everyday thing] makes you [impossible result]'. "
    "Make episode_ideas such one-line rule shells. Characters: Eddie plus recurring side characters."
)


def make_series(niche, roblox: bool = False):
    from . import writer
    from .pipeline import Series

    notes = ""
    while True:
        with console.status("Designing the series and characters…"):
            bible = writer.create_bible(niche, (ROBLOX_NOTES + " " + notes) if roblox else notes)
        if roblox:
            bible.format = "shorts"
        show_bible(bible)
        ans = Prompt.ask("Keep this series? [bold]y[/]es / [bold]r[/]edo with notes", choices=["y", "r"], default="y")
        if ans == "y":
            series = Series.create(bible, niche)
            series.set_style("roblox" if roblox else "toon")
            console.print(f"Saved series to [bold]{series.root}[/]")
            return series
        notes = Prompt.ask("What should change?")


def make_episode(series, args) -> None:
    from . import writer

    number = series.next_number()
    premise, notes = args.premise or "", ""
    roblox = series.style == "roblox"
    while True:
        with console.status(f"Writing episode {number}…"):
            if roblox:
                from . import storykit

                script = storykit.write_story(series.bible, number, series.history(), premise, notes)
            else:
                script = writer.write_episode(series.bible, number, series.history(), premise, notes)
        show_story(script) if roblox else show_script(script)
        if args.yes:
            break
        ans = Prompt.ask("Produce this? [bold]y[/]es / [bold]r[/]ewrite with notes / [bold]q[/]uit",
                         choices=["y", "r", "q"], default="y")
        if ans == "y":
            break
        if ans == "q":
            return
        notes = Prompt.ask("Notes for the rewrite")
    series.save_script(number, script)
    produce_and_upload(series, number, args)


def produce_and_upload(series, number: int, args, publish_at: str | None = None) -> None:
    from . import pipeline

    if series.style == "roblox":
        out = pipeline.produce_story(series, number, review=not getattr(args, "no_review", False))
    else:
        out = pipeline.produce(series, number, style=args.style, force=getattr(args, "force", False))
    console.print(Panel(f"Video: [bold]{out['video']}[/]\nThumbnail: [bold]{out['thumbnail']}[/]",
                        title=f"Episode {number} ready", border_style="green"))
    if not args.upload:
        console.print("Watch it, then upload with: "
                      f"[bold]python -m toonforge upload {series.root.name} {number} --privacy public[/]")
        return
    if not args.yes and not Confirm.ask(f"Upload to YouTube as [bold]{args.privacy}[/]?", default=False):
        return
    res = pipeline.upload_episode(series, number, privacy=args.privacy, publish_at=publish_at or args.schedule)
    console.print(f"[green]Uploaded:[/] {res['url']} ({res['privacy']}"
                  f"{', goes live ' + res['publish_at'] if res.get('publish_at') else ''})")


# ------------------------------------------------------------------ commands

def cmd_start(args) -> None:
    interest = args.interest or Prompt.ask("Any topic/interest to focus on? (enter to skip)", default="")
    if args.roblox:
        interest = ("Roblox-style animated story shorts ('In this world, X makes you Y', first-person narrator). "
                    + interest).strip()
    niche = pick_niche(interest)
    series = make_series(niche, roblox=args.roblox)
    if Confirm.ask("Make episode 1 now?", default=True):
        make_episode(series, args)


def cmd_niches(args) -> None:
    from . import niche as niche_mod

    with console.status("Researching…"):
        show_niches(niche_mod.find_niches(args.interest or ""))


def cmd_episode(args) -> None:
    from .pipeline import Series

    series = Series.load(args.series)
    start = dt.datetime.fromisoformat(args.schedule.replace("Z", "+00:00")) if args.schedule else None
    for i in range(args.count):
        if start is not None:
            args.schedule = (start + dt.timedelta(hours=args.every_hours * i)).strftime("%Y-%m-%dT%H:%M:%SZ")
        make_episode(series, args)


def cmd_produce(args) -> None:
    from .pipeline import Series

    produce_and_upload(Series.load(args.series), args.number, args)


def cmd_upload(args) -> None:
    from . import pipeline
    from .pipeline import Series

    series = Series.load(args.series)
    res = pipeline.upload_episode(series, args.number, privacy=args.privacy, publish_at=args.schedule)
    console.print(f"[green]Uploaded:[/] {res['url']} ({res['privacy']})")


def cmd_list(args) -> None:
    from .pipeline import Series

    root = settings.projects_dir
    if not root.exists():
        console.print("No series yet. Run: python -m toonforge start")
        return
    t = Table(title="Your series")
    for col in ("Slug", "Title", "Format", "Episodes", "Uploaded"):
        t.add_column(col)
    for d in sorted(p for p in root.iterdir() if (p / "series.json").exists()):
        s = Series(d)
        eps = s.episodes()
        up = sum((s.episode_dir(n) / "upload.json").exists() for n in eps)
        t.add_row(d.name, s.bible.title, s.bible.format, str(len(eps)), str(up))
    console.print(t)


def cmd_demo(args) -> None:
    from .models import EpisodeScript, SeriesBible
    from .pipeline import Series

    bible = SeriesBible.model_validate_json((EXAMPLES / "sample_bible.json").read_text())
    root = settings.projects_dir / "demo-bloop-and-zig"
    if args.force and root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True, exist_ok=True)
    (root / "series.json").write_text(bible.model_dump_json(indent=2))
    series = Series(root)
    if not series.episodes():
        series.save_script(1, EpisodeScript.model_validate_json((EXAMPLES / "sample_episode.json").read_text()))
    args.upload = False
    produce_and_upload(series, 1, args)


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="toonforge", description="Auto-animated YouTube series maker")
    p.add_argument("--quality", choices=["preview", "final"], help="render quality (default: final)")
    p.add_argument("--style", choices=["toon", "soft"], default="toon", help="cel-shaded toon or soft 3D look")
    sub = p.add_subparsers(dest="cmd", required=True)

    def prod_flags(sp):
        sp.add_argument("--upload", action="store_true", help="upload to YouTube when done (asks first)")
        sp.add_argument("--privacy", choices=["private", "unlisted", "public"], default="private")
        sp.add_argument("--schedule", help="publish time, RFC 3339 UTC e.g. 2026-12-01T17:00:00Z")
        sp.add_argument("--yes", action="store_true", help="don't ask for approvals")
        sp.add_argument("--force", action="store_true", help="redo every production step")
        sp.add_argument("--no-review", action="store_true", help="roblox style: skip Claude's preview check")

    sp = sub.add_parser("start", help="find viral niches, pick one, create a series, make episode 1")
    sp.add_argument("--interest", help="optional topic to steer the niche research")
    sp.add_argument("--roblox", action="store_true", help="Roblox-style story shorts (bundled story kit, Blender 5)")
    sp.add_argument("--premise", help="optional premise for episode 1")
    prod_flags(sp)
    sp.set_defaults(func=cmd_start)

    sp = sub.add_parser("niches", help="only show viral niche options")
    sp.add_argument("--interest")
    sp.set_defaults(func=cmd_niches)

    sp = sub.add_parser("episode", help="write and produce the next episode(s) of a series")
    sp.add_argument("series")
    sp.add_argument("--premise")
    sp.add_argument("--count", type=int, default=1, help="how many episodes to make")
    sp.add_argument("--every-hours", type=float, default=24, help="spacing between scheduled episodes")
    prod_flags(sp)
    sp.set_defaults(func=cmd_episode)

    sp = sub.add_parser("produce", help="(re)produce an existing episode script")
    sp.add_argument("series")
    sp.add_argument("number", type=int)
    prod_flags(sp)
    sp.set_defaults(func=cmd_produce)

    sp = sub.add_parser("upload", help="upload a finished episode")
    sp.add_argument("series")
    sp.add_argument("number", type=int)
    sp.add_argument("--privacy", choices=["private", "unlisted", "public"], default="private")
    sp.add_argument("--schedule")
    sp.set_defaults(func=cmd_upload)

    sp = sub.add_parser("list", help="list your series")
    sp.set_defaults(func=cmd_list)

    sp = sub.add_parser("demo", help="render the bundled sample episode (no API keys needed)")
    prod_flags(sp)
    sp.set_defaults(func=cmd_demo)

    args = p.parse_args(argv)
    if args.quality:
        settings.quality = args.quality
    if not shutil.which(settings.blender_bin) and not Path(settings.blender_bin).exists():
        console.print("[red]Blender not found.[/] Install Blender 4.x and put it on PATH, or set BLENDER_BIN.")
        sys.exit(1)
    try:
        args.func(args)
    except KeyboardInterrupt:
        console.print("\nStopped. Re-run the same command to resume where you left off.")


if __name__ == "__main__":
    main()
