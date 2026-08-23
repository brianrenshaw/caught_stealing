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

### The cutoff trap

That last sentence is the whole trap. A pull made on the morning of August 22
covers games **through August 21**, and the first three published posts all said
"through August 22" because the publication date got mistaken for the data
cutoff. Write the span as "through the games of <date>" and reconcile it to the
official W-L on that date: 130 games and 66-64 is August 21, while August 22
is 131 and 66-65.

Pin every fetch to that cutoff with an explicit `endDate`. Player and team lines
support `stats=byDateRange&startDate=...&endDate=...`; the plain `stats=season`
endpoint moves overnight, so a rerun the next day silently shifts the league
totals and every FIP derived from them. The 2026 FIP constant computed on the
morning of August 22 was 3.074 against 3.077 the day before, which is enough to
flip a published FIP by a hundredth.

## Definitions

| Term | Definition |
| --- | --- |
| Led after 6 | Running score after the last half of the 6th favors the club |
| Tied after 6 | Running score after the 6th is tied |
| Surrendered the lead | Led after 6, then reached a half-inning at or behind |
| Fell behind | Surrendered the lead and actually trailed, rather than only tying |
| Held a lead in the 7th or later | Led after 6, **or** went ahead at any later half |
| Trailed late | Trailed after 6, **or** fell behind at any later half |
| Comeback win | Trailed late and won |
| Net | Comeback wins minus late-lead losses |

"Surrendered the lead" counts a tie as a surrender. A one-run lead that becomes a
tie has been given away in the sense the question is asking about, even though
the club is not yet losing.

### Measuring the deficit

The size of a comeback must be measured from the after-6 state onward, including
that state itself, rather than from the 7th inning onward. A club that trailed
3-5 after six and scored seven in the top of the 7th never trails at any
half-inning numbered above 6, so a deficit computed only over those points comes
back negative and the game drops out of the comeback set entirely. The July 2
game in Atlanta is the case that exposed this.

The same asymmetry does not affect `held_late`, which is why the bug survived one
round of review: the lead-side definition already special-cases the after-6 state
by starting from `led6`.

## Reproducing

```bash
uv run python -m scripts.analysis.late_leads                      # season to date
uv run python -m scripts.analysis.late_leads --end 2026-08-22     # frozen date
uv run python -m scripts.analysis.late_leads --league             # 30-team table
uv run python -m scripts.analysis.late_leads --team 158           # any club
uv run python -m scripts.analysis.late_leads --json out.json      # full rows
uv run python -m scripts.analysis.late_leads --rates              # league-relative rates
```

The league table doubles the work, since each game is classified once for the
home club and once for the away club, and it pulls the full slate rather than one
team's schedule.

## Rates, and the margin trap

Raw counts reward opportunity. A club that reaches the seventh tied or ahead more
often than anyone has more chances to lose from there, so "13 late-lead losses"
says as much about opportunity as about ability.

Correcting for opportunity alone is not enough either. "Leading after six" lumps
a one-run lead with a seven-run lead, and the league converts those at .699 and
about .985. A club holding thin leads loses more of them than a flat league win
rate predicts, without being any worse at holding them.

`--rates` matches each lead to the league's win rate at that exact margin. For
the 2026 Cardinals it moves the verdict from below average to average:

| Method | Delta |
| --- | --- |
| Flat league rate (.864 leading, .500 tied) | -1.22 games |
| Margin-matched | **+0.05 games** |

Their mean lead after six is 2.87 against a league 3.29, and a third of their
leads are a single run against a league quarter. Any comparison that skips this
step will call a thin-lead club bad at protecting leads.

## Runs, and where leverage hides

Outcome measures and run measures disagree here, and both are right. From the
seventh inning on the Cardinals are 34 runs worse than a league-average club, yet
their record from those spots is average. `--rates` splits the 34 by game state:

| Game state after six | Games | Runs allowed | Runs scored | Net |
| --- | ---: | ---: | ---: | ---: |
| Within three | 101 | +29.8 | +8.8 | -21.0 |
| Already decided | 29 | -6.8 | -19.8 | -13.0 |

Two things fall out. The bullpen damage is concentrated in close games rather
than blowouts, so it cannot be waved off as garbage time. And the blowout deficit
is entirely the offense going quiet, which is a different problem wearing the
same total.

The per-inning breakdown locates the bullpen half precisely. The seventh runs
below league average and the ninth is fourth worst in baseball, worth about 19
runs on its own.

## Attributing runs to pitchers

When a reliever inherits runners and they score, the runs belong to the pitcher
who put them on, not the one on the mound. The MLB API exposes this as
`responsiblePitcher` on each scoring runner. The two attributions disagree
materially: charging by pitcher-on-mound gives O'Brien 22 ninth-inning runs and
Svanson 15, while responsible-pitcher scoring reverses them to Svanson 20 and
O'Brien 19. Use `responsiblePitcher`, which is what a box score does.

## Publication vocabulary

The margin matching, run decompositions, and expected-wins arithmetic in this
document are **internal checks**. They stay here. Published prose uses the
field's own metrics, each grounded to its home on first use and explained in
plain language before it does any work.

The toolbox is anything a FanGraphs or Baseball-Reference player page prints:
save conversion and blown saves (official), win probability added, FanGraphs'
shutdowns and meltdowns (an outing that moves the team's win odds by at least
six percentage points either way), leverage index and gmLI, FIP and xFIP, ERA+,
OPS+ and wRC+, BABIP, LOB%, K%/BB%/K-BB%, inherited runners scored, Bill James's
Pythagorean expectation credited to Baseball-Reference, and plain records like
"53-8 when leading after six" against the league rate.

Every metric carries a scale anchor so the reader can judge the number: ERA+ 100
is average, leverage index 1.0 is an average moment and 1.5 the high-leverage
line, and the league value belongs in the table beside the player's. The 2026
league marks are ERA 4.16, FIP 4.16, BABIP .289, LOB% 72.4%, BB/9 3.43, HR/9
1.17, K% 22.1, computed from all thirty clubs through the games of August 21.
The FIP constant that sets league FIP equal to league ERA is 3.077.

"How this was counted" carries the formula, the constant, and every place the
published figure will differ: ERA+ computed here has no park adjustment, so
Baseball-Reference's will differ; leverage index and win probability are MLB's
play-by-play values and will not match FanGraphs to the decimal.

FanGraphs blocks direct scraping (403 on both pybaseball's legacy endpoint and
their JSON leaderboard API), so SD/MD and WPA are computed from MLB's own
win-probability feed at `/api/v1/game/{gamePk}/winProbability`. Two traps:
`homeTeamWinProbabilityAdded` is in **percentage points**, so divide by 100
always and unconditionally (a value-dependent guard silently treats small
appearances as whole wins), and entries map to plays by `atBatIndex`, with the
game's starting pitcher excluded when counting relief outings.

## Results, 2026 through the games of August 21

| Split | Record |
| --- | --- |
| Led after 6 | 53-8 |
| Tied after 6 | 8-11 |
| Led or tied after 6 | 61-19 |
| Held a lead in the 7th or later | 66-13 |

Nine of the 53 wins came after the lead was surrendered and won back. Three of
those nine involved actually trailing.

Thirteen losses after a 7th-inning-or-later lead ties Pittsburgh for 7th-most in
baseball against a league mean of 10.5. Detroit leads with 19, Texas has 2.

Running the test in the other direction gives 11 comeback wins, four of them from
a deficit still standing when the ninth began. Against 13 late-lead losses that
is a net of -2, which places St. Louis 21st on raw counts. Margin-matched, the
same club is +0.05 games, and its Pythagorean record is 65.9 against 66 actual.
The raw counts and the rates tell different stories, and the rates are the ones
that survive a control.

Three of the 11 comebacks are also among the 9 blow-and-recover games, since the
club surrendered its own lead, fell behind, and climbed back. The two lists
overlap and must not be added together.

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

Long-form pieces live in the Blot folder under `Posts/Analysis/`, alongside the
`Posts/MLB/` roundups. `scripts/publish_analysis.py` does the mechanical work:

```bash
uv run python -m scripts.publish_analysis \
    --body draft.md \
    --slug cardinals-late-leads \
    --title "Even or Ahead After Six" \
    --summary "One sentence for the gallery card and og:description." \
    --stat "61-19"
```

The body file is prose only, with no metadata header and no leading H1, since Blot
takes the title from the metadata block the script writes. Re-running with the
same `--slug` and `--date` updates the post in place rather than creating a
second one, because the `Link:` value is what Blot keys on.

What it handles:

- Player names go through `linkify_players()` against `fantasy_baseball.db`, so
  they resolve to Baseball Savant. Names absent from the players table stay plain.
- The OG banner comes from `generate_analysis_banner()` in
  `app.services.og_banner`, sharing the daily banner's logo, palette, and
  proportions. The underscore-prefixed filename keeps Blot from publishing the
  PNG as a standalone photo post, and it is referenced both in the `Thumbnail`
  metadata and as the first inline image.
- A copy is mirrored to `data/content/analysis/` so the post survives anything
  that happens to the Dropbox folder. That directory is gitignored, matching the
  daily reports, so the mirror is a local backup rather than version control.

Prose follows `Trust the Reader.md`: no em dashes, no corrective contrast, no
false-transition paragraph openers, and none of the AI-tell vocabulary.

Write baseball in baseball words. Say "tied", not "level" or "all square".
Baseball has no clock, so nothing is ever "on the clock". Games are games rather
than matches or fixtures, teams are teams or clubs rather than sides, the
standings are not a table, and the playing surface is a field or a diamond
rather than a pitch. The same rule is now built into the writer prompts in
`scripts/cardinals_daily_report.py` and `scripts/mlb_daily_roundup.py`, so the
automated reports are held to it too.

## Verifying a post before it ships

Both published posts were fact-checked by independent agents that re-pulled the
API and recomputed every figure from scratch, which caught seven wrong numbers in
the late-lead post and five in the Stanek post. Two checks did most of the work:

- **Reconcile to a season total.** The three after-six buckets must account for
  every game and sum to the official W-L. A bucket total of 126 games instead of
  130 is what exposed the postponed-game de-duplication bug.
- **Recompute rate stats from raw innings.** Summing innings as decimals is the
  single most likely arithmetic error, since `0.2` means two outs. Any monthly or
  split ERA must reconcile to the official season line before it is published.

Counts derived by eye from a printed table are the other repeat offender. Every
"five of the eight" style claim should be produced by code, not by reading a
column.

`scripts/analysis/audit_post.py` mechanises the third category, the one a careful
read does not catch:

```bash
uv run python -m scripts.analysis.audit_post data/content/analysis/*.md
```

It re-fetches the season and checks every dated table row for two things: that
some real game matches a score in the row, and that extra-inning markers are
present exactly where the game went past nine. It exits non-zero on any problem,
so it can gate a publish.

Rows are matched by score, never by date. Three dates in 2026 carry two Cardinals
games (May 23, July 7, August 17), and a date-keyed lookup silently picks the
wrong one. The throwaway version of this audit did precisely that and reported a
correct row as broken.
