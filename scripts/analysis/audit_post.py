"""Audit a published Analysis post against the MLB Stats API.

Catches the two mistakes that survive a careful read of the prose:

1. A final score in a table that no real game matches, which means a
   transcription error or a score written in the wrong direction.
2. A missing or spurious extra-inning marker, "(10)" / "(11)".

Rows are matched to games by SCORE, never by date. Three dates in 2026 carry two
Cardinals games (May 23, July 7, August 17), so a date-keyed lookup silently
grabs the wrong one and reports a false positive. That is not hypothetical: it
happened while writing the audit this script replaces.

Scores are assumed to read subject-team first, which is the convention the
Analysis posts declare.

Usage:
    uv run python -m scripts.analysis.audit_post data/content/analysis/*.md
    uv run python -m scripts.analysis.audit_post --team 138 --season 2026 post.md
"""

from __future__ import annotations

import argparse
import datetime
import re
import sys
from collections import defaultdict
from pathlib import Path

from scripts.analysis.late_leads import fetch_games, is_analyzable

# A markdown table row whose first cell is a date like "Jul 19" or "Aug 3".
ROW_RE = re.compile(r"^\|\s*([A-Z][a-z]{2}\.?\s+\d{1,2})\s*\|(.*)\|?\s*$")
SCORE_RE = re.compile(r"\b(\d{1,2})-(\d{1,2})\b")
MARKER_RE = re.compile(r"\((1\d)\)")


def load_games(team_id: int, start: str, end: str) -> dict[str, list[tuple[int, int, int]]]:
    """Map "Mon D" -> list of (team_runs, opp_runs, innings) for that date."""
    out: dict[str, list[tuple[int, int, int]]] = defaultdict(list)
    for g in fetch_games(start, end, team_id):
        if not is_analyzable(g):
            continue
        home = g["teams"]["home"]["team"]["id"] == team_id
        side, opp = ("home", "away") if home else ("away", "home")
        d = datetime.date.fromisoformat(g["officialDate"])
        out[f"{d.strftime('%b')} {d.day}"].append(
            (
                g["teams"][side]["score"],
                g["teams"][opp]["score"],
                len(g["linescore"]["innings"]),
            )
        )
    return out


def audit(path: Path, games: dict[str, list[tuple[int, int, int]]]) -> list[str]:
    problems: list[str] = []
    for lineno, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        m = ROW_RE.match(raw.strip())
        if not m:
            continue
        label = re.sub(r"\.\s+", " ", m.group(1))
        if label not in games:
            continue
        row = m.group(2)
        pairs = {(int(a), int(b)) for a, b in SCORE_RE.findall(row)}
        if not pairs:
            continue
        # A row is matched by any score in it equalling a real final for that date.
        matches = [g for g in games[label] if (g[0], g[1]) in pairs]
        if not matches:
            finals = ", ".join(f"{g[0]}-{g[1]}" for g in games[label])
            problems.append(
                f"{path.name}:{lineno}  no game matches any score in this row "
                f"({label}; actual finals: {finals})\n    {raw.strip()[:100]}"
            )
            continue
        innings = matches[0][2]
        marker = MARKER_RE.search(row)
        marked = int(marker.group(1)) if marker else None
        if innings > 9 and marked != innings:
            problems.append(
                f"{path.name}:{lineno}  {label} went {innings} innings, "
                f"row marks {marked or 'nothing'}\n    {raw.strip()[:100]}"
            )
        elif innings == 9 and marked is not None:
            problems.append(
                f"{path.name}:{lineno}  {label} went 9 innings but row marks ({marked})"
                f"\n    {raw.strip()[:100]}"
            )
    return problems


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("posts", nargs="+", help="markdown files to audit")
    ap.add_argument("--team", type=int, default=138)
    ap.add_argument("--start", default=f"{datetime.date.today().year}-03-01")
    ap.add_argument("--end", default=datetime.date.today().isoformat())
    args = ap.parse_args()

    games = load_games(args.team, args.start, args.end)
    problems: list[str] = []
    for p in args.posts:
        path = Path(p)
        if not path.exists():
            problems.append(f"{p}: not found")
            continue
        problems.extend(audit(path, games))

    if problems:
        print(f"{len(problems)} problem(s):\n")
        for p in problems:
            print(p)
        sys.exit(1)
    print(f"OK: {len(args.posts)} post(s), no score or extra-inning marker problems")


if __name__ == "__main__":
    main()
