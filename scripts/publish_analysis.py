"""Publish a long-form Analysis post to Blot and mirror it into the repo.

Analysis posts are written by hand rather than generated on a schedule, so this
takes a plain markdown body and does the mechanical parts the daily pipeline
already does for game recaps: link player names to Baseball Savant, render an OG
banner, write the Blot metadata header, drop the post in the Blot Posts/Analysis
folder, and keep a copy under data/content/analysis so the post survives anything
that happens to Dropbox.

The body file is prose only. No metadata header and no leading H1, since Blot
takes the title from the metadata block this script writes.

Usage:
    uv run python -m scripts.publish_analysis \
        --body draft.md \
        --slug cardinals-late-leads \
        --title "Even or Ahead After Six" \
        --summary "..." \
        --stat "61-19"
"""

from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path

from app.services.og_banner import generate_analysis_banner
from app.services.player_linking import (
    linkify_players,
    load_player_links,
    unnest_broken_player_links,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DB_PATH = PROJECT_ROOT / "fantasy_baseball.db"
MIRROR_DIR = PROJECT_ROOT / "data" / "content" / "analysis"
BLOT_ANALYSIS_DIR = Path(
    "/Users/brianrenshaw/Library/CloudStorage/"
    "Dropbox-Brianrenshawmedia/Brian Renshaw/Apps/Blot/Lankford Legends/Posts/Analysis"
)


def build_post(
    body: str,
    *,
    title: str,
    slug: str,
    summary: str,
    post_date: date,
    banner_name: str,
    link_players: bool = True,
) -> str:
    """Return the finished post: Blot metadata header, banner image, linked body."""
    if link_players:
        links = load_player_links(DB_PATH)
        body = unnest_broken_player_links(linkify_players(body, links))

    header = (
        f"Title: {title}\n"
        f"Date: {post_date.isoformat()}\n"
        f"Summary: {summary}\n"
        f"Link: {slug}-{post_date.isoformat()}\n"
        "Tags: Cardinals, Analysis\n"
        f"Thumbnail: {banner_name}\n"
        "Comments: No\n"
        "\n"
    )
    return f"{header}![{title}]({banner_name})\n\n{body.lstrip()}"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--body", required=True, help="markdown file holding the post body")
    ap.add_argument("--slug", required=True, help="link slug, date is appended")
    ap.add_argument("--title", required=True)
    ap.add_argument("--summary", required=True)
    ap.add_argument("--stat", help="headline figure for the banner, e.g. 61-19")
    ap.add_argument("--subtitle", help="banner subtitle, defaults to the long date")
    ap.add_argument("--date", default=date.today().isoformat())
    ap.add_argument("--no-link-players", action="store_true")
    args = ap.parse_args()

    post_date = date.fromisoformat(args.date)
    stem = f"{post_date.isoformat()}-{args.slug}"
    # Underscore prefix keeps Blot from publishing the PNG as its own photo post.
    banner_name = f"_{stem}.png"

    if not BLOT_ANALYSIS_DIR.exists():
        raise SystemExit(
            f"Blot Analysis folder not found at {BLOT_ANALYSIS_DIR} (is Dropbox running?)"
        )

    generate_analysis_banner(
        title=args.title,
        out_path=BLOT_ANALYSIS_DIR / banner_name,
        stat=args.stat,
        subtitle=args.subtitle or post_date.strftime("%B %-d, %Y"),
    )

    post = build_post(
        Path(args.body).read_text(encoding="utf-8"),
        title=args.title,
        slug=args.slug,
        summary=args.summary,
        post_date=post_date,
        banner_name=banner_name,
        link_players=not args.no_link_players,
    )

    blot_path = BLOT_ANALYSIS_DIR / f"{stem}.md"
    blot_path.write_text(post, encoding="utf-8")

    MIRROR_DIR.mkdir(parents=True, exist_ok=True)
    mirror_path = MIRROR_DIR / f"{post_date.isoformat()}_{args.slug}.md"
    mirror_path.write_text(post, encoding="utf-8")

    print(f"Blot:   {blot_path}")
    print(f"Mirror: {mirror_path}")
    print(f"Banner: {banner_name}")


if __name__ == "__main__":
    main()
