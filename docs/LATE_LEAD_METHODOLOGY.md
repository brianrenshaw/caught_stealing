# Late-Lead Methodology

How the "Cardinals lost after leading in the sixth" numbers are computed, and
the decisions behind them. Companion to `scripts/analysis/late_leads.py`.

## Question

Three related questions, each a different definition of the same intuition:

1. How often does the club lose after **leading through six complete innings**?
2. How often does it **surrender that lead and win anyway**?
3. How often does it lose after **holding a lead at any point from the 7th on**,
   regardless of where it stood after six?

Question 3 is the broadest and the one worth quoting, because it catches games
where the club was tied or trailing after six, went ahead later, and still lost.

## Data source

A single MLB Stats API schedule call per date chunk:

```
GET https://statsapi.mlb.com/api/v1/schedule
      ?sportId=1&teamId=138&startDate=…&endDate=…&gameType=R&hydrate=linescore
```

The `linescore` hydration returns per-inning runs for both clubs, which is
everything needed. No boxscore or play-by-play call is required for the counts.
Pitcher decisions and blown saves need `/api/v1.1/game/{gamePk}/feed/live`.

`gameType=R` restricts to the regular season. Spring training and postseason
games would otherwise appear and distort the denominator.

## Reconstructing half-innings

Per-inning run totals are not enough on their own. A game where the club leads
2-1 entering the 7th, allows two in the top half and scores one in the bottom,
shows as `7: 1-2` at inning granularity, which hides the fact that the lead was
already gone before they batted.

The half-inning sequence is rebuilt by walking each inning in order and applying
the away half before the home half. That yields a running score after every half
played, which is what the "when did it flip" column reports.

Two edge cases matter:

- **An unplayed bottom half.** When the home club leads after the top of the 9th
  they do not bat, and the API returns no `runs` key for that half. Treating a
  missing value as zero would invent a scoreless frame. The script skips halves
  where `runs is None`.
- **Walk-offs.** The final half ends mid-inning. Nothing special is needed since
  the linescore already reports only the runs that scored.

## Which games count

A game is analyzed when its `codedGameState` is `F` (Final) or `O` (Game Over)
**and** it reached at least six complete innings. A rain-shortened five-inning
game has no "after the sixth" state to evaluate, so it is excluded rather than
scored as a win.

### The postponed-game trap

A postponed game and the game that actually gets played **share a `gamePk` and
both appear on the schedule**. In 2026 the Cardinals had four such pairs
(April 4 aside, the dates were May 23, July 7, July 23, August 17), each showing
one `Postponed` row and one `Final` row on the same date.

These games count. They were played and they have results. Naive de-duplication
by `gamePk` will keep whichever row it saw first, and if that is the `Postponed`
row the played game vanishes from the sample. `fetch_games()` resolves this by
preferring the row whose state is `F` or `O`:

```python
prior = best.get(g["gamePk"])
if prior is None or (
    prior["status"]["codedGameState"] not in ("F", "O")
    and g["status"]["codedGameState"] in ("F", "O")
):
    best[g["gamePk"]] = g
```

Skipping de-duplication entirely also works for a single-team pull, since the
`Postponed` row has zero innings and fails the six-inning test. It breaks on the
league-wide pull, where every game is seen twice (once per club).

The schedule returns 135 rows for the 2026 Cardinals through August 22, covering
131 unique games: 130 played and one scheduled for that evening.

## Definitions

| Term | Definition |
| --- | --- |
| Led after 6 | Running score after the last half of the 6th favors the club |
| Tied after 6 | Running score after the 6th is level |
| Surrendered the lead | Led after 6, then reached a half-inning at or behind |
| Fell behind | Surrendered the lead and actually trailed, rather than only tying |
| Held a lead in the 7th or later | Led after 6, **or** went ahead at any later half |

"Surrendered the lead" counts a tie as a surrender. A one-run lead that becomes a
tie has been given away in the sense the question is asking about, even though
the club is not yet losing.

## Reproducing

```bash
uv run python -m scripts.analysis.late_leads                      # season to date
uv run python -m scripts.analysis.late_leads --end 2026-08-22     # frozen date
uv run python -m scripts.analysis.late_leads --league             # 30-team table
uv run python -m scripts.analysis.late_leads --team 158           # any club
uv run python -m scripts.analysis.late_leads --json out.json      # full rows
```

The league table doubles the work, since each game is classified once for the
home club and once for the away club, and it pulls the full slate rather than one
team's schedule.

## Results, 2026 through August 22

| Split | Record |
| --- | --- |
| Led after 6 | 53-8 |
| Tied after 6 | 8-11 |
| Led or tied after 6 | 61-19 |
| Held a lead in the 7th or later | 66-13 |

Nine of the 53 wins came after the lead was surrendered and won back. Three of
those nine involved actually trailing.

Thirteen losses after a 7th-inning-or-later lead ranks 8th-most in baseball
against a league mean of 10.5. Detroit leads with 19, Texas has 2.

## Known limits

- **Leverage is ignored.** A four-run lead handed over counts the same as a
  one-run lead. Weighting by win probability at the moment of the lead would be
  the natural refinement, and the `feed/live` endpoint carries the WPA needed.
- **No park or opponent adjustment.** The league table compares raw counts, so a
  club that simply reaches the 7th ahead more often has more chances to blow one.
  The rate column in the script output partly addresses this.
- **Ties after six are not blown leads.** They are reported alongside because
  they share the bullpen story, and three of those 11 losses did involve taking a
  lead after the sixth.

## Publishing an Analysis post

Longer pieces live in the Blot folder under `Posts/Analysis/`, alongside the
`Posts/MLB/` roundups. The publishing conventions match the daily reports:

- Blot metadata at the top (`Title`, `Date`, `Summary`, `Link`, `Tags`,
  `Thumbnail`, `Comments`), a blank line, then the body. No YAML frontmatter and
  no leading H1, since Blot takes the title from the metadata.
- Player names go through `linkify_players()` from
  `app.services.player_linking`, using the same `fantasy_baseball.db` map the
  daily reports use, so names resolve to Baseball Savant. Names absent from the
  players table stay as plain text.
- The OG banner comes from `generate_analysis_banner()` in
  `app.services.og_banner`, which takes a title, an optional headline figure, and
  an optional subtitle. It shares the daily banner's logo, palette, and
  proportions. The filename must start with an underscore so Blot treats the PNG
  as an asset of the post rather than publishing it as a standalone photo post,
  and it is referenced both in the `Thumbnail` metadata and as the first inline
  image.

Prose follows `Trust the Reader.md`: no em dashes, no corrective contrast, and no
false-transition paragraph openers.
