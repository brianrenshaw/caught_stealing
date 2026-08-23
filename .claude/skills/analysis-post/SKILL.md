---
name: analysis-post
description: Write, verify, and publish a long-form Cardinals Analysis post to the Blot site (Posts/Analysis). Use when Brian asks for an analysis post, a statistical writeup, a deep-dive piece, or an update to an existing Analysis post. Enforces beat-writer prose, sabermetrics grounded to their source and explained in-text, code-derived numbers, adversarial verification, and the audit pass. Not for the automated daily reports.
---

# Analysis Post Workflow

Long-form pieces for the Lankford Legends Blot site. The pipeline below is the
reason the first two posts survived adversarial fact-checking; every step is
mandatory, especially verification. Reference: `docs/LATE_LEAD_METHODOLOGY.md`.

## 1. Compute before writing

Every number in the post comes from code, never from reading a printed table or
transcribing an agent's output by eye. Miscounted "five of the eight" claims and
misread venue columns were the largest error class across twelve found in the
first drafts. Reuse `scripts/analysis/late_leads.py` (`--rates`, `--league`) or
write fresh scripts in the scratchpad.

Data traps, all hit before:

- A postponed game and its makeup **share a gamePk** and both appear on the
  schedule. De-duplicate preferring the F/O row, or four games vanish.
  Reconcile buckets to the official W-L; that check catches it.
- Three 2026 dates carry two Cardinals games (May 23, Jul 7, Aug 17). **Never
  identify a game by date alone**; match by gamePk or final score.
- Innings pitched use baseball notation: `0.2` means two outs. Convert to
  thirds before summing; reconcile totals to the official season line.
- `winProbability` feed values are **percentage points**: divide by 100 always
  and unconditionally. Entries map to plays by `atBatIndex`; exclude the
  starter when counting relief outings.
- A half-inning with `runs: None` was never played; skip it, don't zero it.
- Attribute inherited runners to the `responsiblePitcher`, not whoever was on
  the mound. When a claim rests on runs charged to a reliever, check
  `inheritedRunners` too and say which it was.
- The cutoff is the last date with **completed** games, not the date on the
  post. Publishing on the 22nd off games through the 21st and writing "through
  August 22" is wrong. Write the span as "through the games of <date>" and
  reconcile it to the official W-L on that date.
- Pin every fetch to that cutoff with an explicit `endDate` (`stats=byDateRange`
  for players and teams). The plain `stats=season` endpoint moves overnight, so
  a rerun the next day quietly changes the league constant and every FIP
  derived from it.
- The `rosterType=depthChart` roster endpoint **omits players**. It dropped
  Romero (20 holds) and Svanson (7.27 ERA, worst in the pen) from a bullpen
  comparison. Use `fullSeason`, or build the list from everyone who actually
  appeared.

## 2. Write like a beat writer

Voice and vocabulary (memory files carry the full versions):

- **Trust the Reader** (`/Users/brianrenshaw/Projects/Trust the Reader.md`):
  no em dashes, no corrective contrast, no false-transition openers, no comma
  before and/but in compound sentences.
- **No structural AI tells**: no aphoristic openers, no meta-commentary on the
  analysis ("the sharper version of the same failure"), no directing the
  reader's eye ("the column worth staring at"), no metaphor labels for
  categories. If a sentence describes the argument instead of advancing it,
  cut it.
- **Baseball vocabulary**: tied not level, game not match, team not side,
  nothing not nil, standings not table; baseball has no clock.
- **Sabermetrics are welcome, homebrew is not.** Anything FanGraphs or
  Baseball-Reference prints on a player page is fair game and makes the
  analysis better: FIP, xFIP, ERA+, OPS+, wRC+, BABIP, LOB%, K%/BB%/K-BB%,
  WPA, shutdowns and meltdowns (±0.06 WPA), leverage index and gmLI, save
  conversion, blown saves, holds, inherited runners scored, run differential,
  records when leading after N vs the league rate, Bill James's Pythagorean
  expectation. Ground each to its source by name the first time it carries
  weight: "the version Baseball-Reference prints on its standings pages",
  "FanGraphs tracks every relief outing as a shutdown or a meltdown".
  FanGraphs blocks scraping, so compute from MLB's own feeds. Invented
  frameworks (expected-wins deltas, margin matching, run decompositions) stay
  in the methodology doc as internal checks and never reach published prose.
- **Explain the metric in the text and anchor the scale.** One plain sentence
  on what it measures, then what average looks like, before the number does any
  work. "FIP, fielding independent pitching, estimates a pitcher's ERA using
  only the outcomes that need no help from his defense: strikeouts, walks, hit
  batsmen and home runs. A constant sets the league's FIP equal to the league's
  ERA, so the two read on the same scale." Put the league value in the table
  beside the player's so 5.02 against 4.16 needs no arithmetic. Anchors for
  2026: ERA+ 100, LI 1.0 with 1.5 the high-leverage line, league ERA 4.16,
  league FIP 4.16, league BABIP .289, league LOB% 72.4%, league BB/9 3.43,
  league HR/9 1.17, league K% 22.1. A metric with no anchor is a number the
  reader cannot judge. Every post explains its own metrics; a reader arriving
  from a search never saw the sibling post.
- **Publish the formula and the caveat.** "How this was counted" carries the
  exact formula, the constant computed from that season's league totals, and
  every place the figure will differ from the published one: ERA+ here has no
  park adjustment, so Baseball-Reference's will differ; leverage index and win
  probability are MLB's play-by-play values and will not match FanGraphs to the
  decimal. A reader who tries to reconcile a number and cannot is a reader who
  stops trusting the post.
- **Let a metric settle an argument, not decorate one.** ERA against FIP with
  BABIP and LOB% beside them answers whether a season was luck or pitching.
  gmLI answers how a manager actually uses a reliever. WPA with shutdowns and
  meltdowns answers what the outings cost. Pick the two or three that decide
  the question the post is asking and leave the rest of the leaderboard alone.
- **Show the receipts.** Any claim a reader could reasonably doubt gets a table
  under it with the game-by-game detail behind the aggregate: dates, opponents,
  the line, the final. "Svanson has been charged with 20 ninth-inning runs" is
  a number to argue with; the four-row table showing 15 of them across seven
  recorded outs is evidence. Anticipate the obvious challenge and answer it in
  the text (those 20 were not inherited runners, and the post now says so).
  Aggregates alone read as assertion.
- Give a player's **season line** the first time he carries an argument, so a
  startling split has context: Svanson's 20 late runs land differently next to
  a 7.27 ERA in 41 appearances.
- Every score reads **Cardinals first**; state the convention once near the top.
- Extra-inning finals carry `(10)` / `(11)` markers, everywhere a final appears.

Body file is prose only: no metadata header, no leading H1 (Blot takes the
title from the metadata the publisher writes).

## 3. Publish

```bash
uv run python -m scripts.publish_analysis \
    --body <scratchpad>/draft.md \
    --slug <slug> --date YYYY-MM-DD \
    --title "..." --summary "..." --stat "61-19"
```

Re-running with the same slug and date updates the post in place (Blot keys on
the Link field). The publisher handles Savant player links, the OG banner, the
Blot metadata header, and the mirror to `data/content/analysis/`. Keep slug,
date, and banner stat stable across revisions of the same post.

## 4. Verify — mandatory, not optional

Launch at least one adversarial general-purpose agent that recomputes **every
number** in the published post from the MLB Stats API with fresh code (no repo
imports, no reading scratch data), armed with the trap list from step 1. The
prompt must instruct it to assume errors exist, quote exact post text for each
error, and show computed values. For claims that reversed once already
(attribution, leverage splits), verify the contested ones yourself before
applying fixes. If two posts share figures, have the agent check cross-post
consistency and the cross-links.

Apply fixes, republish, and re-run the agent on anything that changed
materially. Track record so far: 10 errors in one rewrite, 5 in another, 3 in
the FanGraphs-currency pass — the pass has never come back empty.

## 5. Audit

```bash
uv run python -m scripts.analysis.audit_post data/content/analysis/<file>.md
```

Non-zero exit blocks publishing. It catches wrong scores and missing or
spurious extra-inning markers, matching rows by score, never by date.

## 6. Close out

Confirm the post renders (Dropbox syncs to Blot), note anything left
unverifiable, and if the piece changed a claim another Analysis post still
makes, update that post in the same session.
