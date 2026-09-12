# Lankford Legends: an automated Cardinals-focused daily digest

## What it is

Lankford Legends is a Cardinals fan blog at [lankfordlegends.co](https://lankfordlegends.co) that publishes two AI-generated posts every morning: a Cardinals game recap ("Cardinals Daily") and a league-wide roundup ("MLB Roundup"). Both are written by Claude at 3 AM, fact-checked against structured baseball data, and published to [Blot.im](https://blot.im) via a Dropbox folder. The whole system runs on a Mac via a scheduled job, uses a Claude Max subscription (not the metered API), and requires no server infrastructure beyond the blog host.

The output is meant to read like a beat writer, not a stat sheet. Every numeric claim in the game story is grounded in explicit data fields, and every play the model describes has to survive a second Claude call whose only job is to catch made-up numbers.

## High-level flow

```
3:00 AM  ┌─ RSS ingest (FanGraphs, Viva El Birdos, Redbird Rants,
         │              The Cardinal Nation, MLB.com, ESPN MLB, etc.)
         │
         ├─ Podcast download + local Whisper transcription
         │  (Locked On Cardinals, Effectively Wild, etc.)
         │
         ├─ Baseball data pulls
         │  ├─ Baseball Savant gamefeed JSON  (per-pitch, WPA, Statcast)
         │  ├─ MLB Stats API                  (boxscores, standings, schedule)
         │  └─ Baseball Reference play-by-play (independent PBP source)
         │
         ├─ Writer   (Claude Opus 5 via `claude -p`)
         │  Produces the full markdown post: prose + tables + Statcast bullets
         │
         ├─ Fact-checker  (a second Claude Opus 5 call)
         │  Reads writer output + the same structured data.
         │  Flags every unsupported numeric or state claim.
         │  If flagged: surgical-edit retry, up to 6 attempts, then quarantine.
         │
         └─ Publish
            ├─ Cardinals Daily → Blot Posts folder (Dropbox)
            └─ MLB Roundup     → Blot Posts/MLB folder (Dropbox)

4:00 AM  Verifier + macOS notification
         Confirms local files exist, Blot posts landed, fact-check passed.
         Any hard-fail check triggers a system notification.
```

## The content pipeline

**RSS ingestion.** A Python script iterates a configured list of RSS feeds (FanGraphs, Viva El Birdos, Redbird Rants, The Cardinal Nation, Pitcher List, MLB.com, ESPN MLB, etc.), downloads new articles, strips them to markdown with `readability` + `markdownify`, and writes them to a `blogs/` folder as `{date}_{source}_{slug}.md` with YAML frontmatter (source, published date, URL, author). Deduplicates by URL against a JSON manifest.

**Podcast ingestion.** Same pattern but for audio: a config of podcast RSS feeds, downloads new episodes as `.mp3` into a `pending/` folder, then invokes the MacWhisper CLI (`mw transcribe`) locally to produce a transcript. Whisper runs on-device on Apple Silicon, so no API cost. The finished transcript gets YAML frontmatter (episode title, date, source, URL) and drops into `transcripts/`. On success the audio and metadata sidecars are deleted; on failure they're left for retry.

Both ingesters take a `--days N` lookback so a failed morning can be recovered by extending the window on the next run.

## The baseball data layer

Three sources, in this priority order:

**Baseball Savant `/gf?game_pk=...` gamefeed.** This is the JSON MLB's broadcast graphics run on. It carries per-pitch velocity, spin rate, exit velocity, xBA, launch angle, plus a WPA (win probability added) leaderboard for the game and a `key_swings` list of the most impactful at-bats. This is the game story's structural spine — every claim in the writer's prose has to map back to a field in this payload.

**MLB Stats API (statsapi Python package).** Boxscores, standings, probable pitchers, schedule, weather, attendance, umpire attributions. Used for the parts of the recap Savant doesn't cover.

**Baseball Reference boxscore play-by-play.** A raw HTML scrape that returns each play-by-play row for a game: play description, outs before/after, base state, pitch sequence, RBI. Purely a cross-reference source for the fact-checker — the writer never sees it, but any claim the fact-checker can't confirm in Savant it tries to confirm in bbref before flagging.

Two independent sources for the same game state matters a lot. Any one source can misrepresent an inning; disagreement between two of them is a bug the fact-checker catches.

## The writer: how it gets to feel like a beat writer

The writer is a single Claude Opus 5 call invoked via `claude -p`, the Claude Code CLI's headless mode. That's the key architectural decision that makes this cheap: `claude -p` draws from the Claude Max subscription, so a big daily writer + fact-checker workload adds zero variable API cost. The subprocess pipes the full context (system prompt + POSTGAME DATA JSON + all ingested blog/podcast content) via stdin, gets back JSON on stdout.

The system prompt is where the beat-writer voice lives. It's a ~140-line block layered into six categories of rule, each fighting a specific way LLMs default to sounding artificial.

### 1. Voice framing

*"You are a St. Louis Cardinals beat writer in the Bernie Miklasz / Derrick Goold tradition. Stat-driven, knowledgeable about the 26-man roster, the bullpen, the rotation, and the farm system. Write in THIRD PERSON about the Cardinals: 'the Cardinals,' 'St. Louis,' 'their rotation.' NEVER use 'I,' 'me,' 'we,' 'us,' 'our.' The reader is a fan. The writer is a reporter."*

The Miklasz/Goold anchor is doing more than flavoring — it's a stylistic reference the model has enough training data on to hit in one shot. "Beat writer" alone gives you generic AP-wire prose. Named beat writers give you a voice.

### 2. Prose rules (the "Trust the Reader" rules)

These are the specific tics that make LLM prose read as LLM prose. Each one is hard-forbidden:

- **No em dashes.** Replace with periods, commas, colons, or restructure. Em dashes are the single strongest tell of AI-generated text; removing them alone gets you halfway to sounding human.
- **No corrective contrast.** Never write "not X but Y," "wasn't X, it was Y," "isn't X, it's Y." State Y directly. Trust the reader to infer what Y excludes. The only exception is when the reader genuinely holds the wrong belief.
- **No false-transition paragraph openers.** Banned list: *"Here's the thing," "What's interesting is," "It's worth noting that," "The reality is," "But here's the catch," "To be clear," "At its core," "This matters because," "Let's be honest," "The truth is," "What people don't realize is."* Every one of these is the model narrating its own rhetorical move instead of just making the point.
- **No comma before "and"/"but" in compound sentences.** Oxford commas in lists of three or more are fine. The specific target is the AI-cadence "The Cardinals lost, and the bullpen was to blame" → "The Cardinals lost and the bullpen was to blame."
- **No pronoun openers when the referent lives in the previous paragraph.** Forces the model to name what it's about to talk about instead of starting with "This is..."
- **No self-restatement.** Do not restate a point in different words. Do not telegraph a conclusion before delivering it. Do not narrate your own rhetorical moves.

These come from a project doc called "Trust the Reader" that's cross-referenced across every writer prompt in the system. It's an evolving list — every time a specific tic slips through and reads as artificial, it gets added.

### 3. Metric restraint

This is the rule set that keeps the prose from becoming a Statcast log dump. Concretely:

- **At most one stat per sentence, and most sentences should carry none.** *"Real beat writers use three or four numbers in a 500-word game story, not thirty."*
- **No EV on soft contact.** Do NOT cite exit velocity on bunts, soft groundouts, or any contact below ~95 mph unless the soft contact IS the story (a 70 mph squib that scored a run, a popup that fell for a hit). A 92 mph flyout is a flyout; do not append the EV.
- **No xBA on routine outs.** xBA earns a mention on barrels that found a glove or on a putaway pitch that suppressed contact.
- **No spin rate unless it's a genuine outlier or the pitch design IS the angle.**
- **No stacked scene-setting.** Do NOT stack weather, attendance, time of game, AND a stat into a single sentence. Scene-setting is one detail at a time, and only when it adds something.

The kicker that goes with this: *"The right cadence is plain English describing what happened, with a number reached for when the number is genuinely the moment (a barrel, a 99 mph heater that froze a hitter, a truly outlier reading). Restraint reads as authority. Stat-stuffing reads as a feed dump."*

### 4. The WPA-in-prose ban

This one came from prose the reader flagged. Sentences like *"The grounder was the second-biggest swing of the game, an 8.1 point jump that pushed St. Louis past 95 percent"* don't sound like a beat writer, they sound like an analyst. The rule that fixed it:

*"WPA numbers do NOT belong in the prose. Use win-probability data to CHOOSE which moments to highlight (which swing decided the game, which was the comeback, which was the pivot). But describe those moments in baseball language: 'the go-ahead single,' 'the play that broke the game open,' 'the last real chance,' 'the swing that flipped it.' NEVER write phrases like 'an 8.1 point jump,' 'the second-biggest swing of the game,' 'pushed St. Louis past 95 percent,' 'a +21.7% WPA swing,' or 'a thirty-point win-probability swing.' The one exception is a truly dramatic comeback where the raw percentage IS the story ('the Cardinals had been down to a 3 percent win probability an inning earlier') — at most once per story, and only when the number is under ~10 percent or over ~90 percent going in."*

The WPA data still shapes the whole narrative — it's what tells the model which at-bats to focus paragraphs on — it just never appears as a number in the prose. The Win Probability Swings table below the prose carries the raw numbers for readers who want them.

### 5. Adjective fidelity and pairing

Two rules that catch a subtle class of hallucination where the model uses the right players but wrong descriptors:

- **Adjective fidelity.** Hit-classification words (line drive, bloop, flare, grounder, lineout, popup) must match the JSON `description` text from `scoring_plays` or `wpa.key_swings`. If the description says "line drive," do not call it a "bloop." If the data says "grounds out, shortstop to first," do not call it a chopper.
- **Strict pitcher-to-batter pairing.** When a pitcher highlight names a batter, you may say "Pitcher X retired/whiffed/punched out Batter Y." When the data block has no `batter` field for that pitch, you must NOT pair it with a specific batter name — describe it as *"an 86 mph Sweeper drew a .020 xBA flyout"* instead of *"his 86 mph Sweeper retired Manny Machado."*

### 6. The kicker rule

The last line of the game story is where LLMs love to over-write. The rule:

*"End with one line that closes the game story using ONLY values present in POSTGAME DATA. WPA percentages do NOT appear in the kicker either — describe the pivot in baseball language, not '30-point swing.' DO NOT mention the upcoming opponent, next series, travel day, records, season-long stats, multi-game streaks, or any cumulative figure not present in POSTGAME DATA."*

A worked before/after that ships with the prompt as illustration:

> **Bad kicker:** *"A 2-1 final on a 74-degree afternoon at American Family Field, decided by a fielding error in the eighth and a 30.0-point Yelich swing on a 93.3 mph Sinker."*
>
> **Good kicker:** *"A 2-3 loss at Petco, the bullpen one pitch short of holding it."*

Weather, ballpark, attendance, and a stat crammed into one closer reads as an AI hitting a checklist. A single sentence of beat-writer judgment reads as a writer.

### 7. Hard rule: no derived numbers

Beyond voice, there's a separate rule set aimed at hallucination specifically. The system prompt enumerates about twenty categories where the model historically inferred values from context, and forbids each with the specific JSON field that grounds it:

- Runs per inning → only assertable from `line_score.innings[i].away.runs`.
- Per-play RBI ("two-run homer") → only when the play's `rbi` field confirms.
- Pitcher exit ("chased," "knocked out") → only from `pitching_line` + bbref PBP showing the last inning the pitcher appeared.
- Outs context ("two-out homer," "leadoff single") → only from bbref `outs` and `runners`. Do not infer.
- Team attribution → read `top_performers[].team_id`. Do not assume the batter belongs to the opposing team.
- Season totals ("his 11th HR") → only when `season_total` is present.
- Strikeout-inning claims ("struck out the side") → only when pitching_line shows K=3 AND bbref PBP shows three Strikeout rows.
- Base-runner advancements → each advancement is its own bbref row. Do not conflate consecutive plays.
- Save/hold numbers → only from the pitcher's `decision` field like `SV, 12`.
- Player role ("pinch-runner," "pinch-hitter") → only from `boxscore.batters[].position` (PH, PR).
- WPA arithmetic → verify pre-play WP = post-play WP − delta before stating both endpoints.
- Biographical color (calendar dates like "Mother's Day," stadium landmarks like "into the Western Metal Supply building," crowd reactions, weather mood, off-field references) → NONE of this is in the JSON. Do not invent setting details.

Each of these enumerates a real category of hallucination we caught the model committing at some point. The prompt now hard-forbids the whole category by name, with a pointer to the JSON field the truth lives in.

## The fact-checker

This is the load-bearing piece. After the writer returns markdown, a second Claude Opus 5 call gets the same structured data (Savant JSON + bbref PBP) plus just the Score and Data section of the draft, with a system prompt that enumerates every verifiable claim category (velocity, EV, spin, xBA, WPA, inning runs, pitching lines, RBI, outs context, pitcher exit, team attribution, save/hold numbers, player role, biographical color like "into the Western Metal Supply building"). It outputs strict JSON: `{verdict: pass|fail, issues: [{claim, category, why_suspect, json_value_if_close}]}`.

The verification is joint: a claim is supported when EITHER source confirms it. This handles the case where Savant records EV to one decimal and bbref records the same play with a slightly different description — as long as one source confirms, the claim stands. It's flagged only when both sources contradict, or neither supports.

On flag, the runner sends the draft back to the writer with a "surgical edit" prompt: here's the previous draft verbatim, here are the flagged phrases with the correct values (when known), replace exactly those phrases and touch nothing else. Loops up to six times. If the sixth attempt still has issues, the draft is quarantined to a `factcheck_failed/` folder with the full issue log for manual review.

In practice, most reports pass on the first try or after one surgical-edit round. Quarantines are rare — usually they indicate an actual data-source disagreement worth investigating rather than a model hallucination.

## Publishing to Blot.im

Blot is a static blog host with a Dropbox integration. You point it at a Dropbox folder, and every markdown file dropped in becomes a post. This is why it's a great match for a script-driven pipeline: the "API" is `Path.write_text()`.

The publish helper does:

1. Take the writer's raw markdown output.
2. Run it through two link-decoration passes:
   - **Player linkification:** every occurrence of a player name gets wrapped in `[Name](baseballsavant.mlb.com/savant-player/...)` using a small SQLite name→MLBAM-ID lookup. Skip matches inside existing markdown link labels so we don't nest `[Maybe [James Wood](savant) Just Thinks...](fangraphs)`.
   - **Source linkification:** every `*(Locked On Cardinals, July 10)*` citation gets auto-linked to the specific article URL when the manifest has it, or the source homepage as a fallback.
3. Build Blot's metadata header — a plain `Title: X\nDate: Y\n...` block (not YAML) at the top of the file.
4. Generate an Open Graph banner: a 1200×630 PNG with the historical Cardinals logo, matchup line, score, W/L chip, date, attendance. The banner filename starts with `_` so Blot doesn't treat it as a standalone photo post. Postponed and off-day games get their own layouts.
5. Write the finished markdown to `~/Dropbox/Apps/Blot/Lankford Legends/Posts/{date}-cardinals-daily.md`. Dropbox syncs to Blot's watcher, Blot picks it up, post goes live in a couple of minutes.

The MLB roundup uses the same helper but writes to `Posts/MLB/` — Blot treats subfolders as tags for filtering.

Two operational gotchas we've hit:

- **Blot sees the file but classifies it as "not a post"** — happened once, seemed to be a stuck Dropbox sync state. Fix was to `rm` the file, wait 15 seconds for Dropbox to register the deletion, then rewrite it. That forces Blot's watcher to re-index from scratch.
- **Nested markdown links** — when the writer produced a headline like `[Maybe James Wood Just Thinks He Has a Tiny Strike Zone](blog-url)` and the player linker ran on it, it wrapped `James Wood` into a Savant link inside the outer label, producing malformed nested markdown. The fix was to precompute the spans of existing link labels each linkify pass and skip matches that fall inside one.

## The Blot theme

Blot ships a default "Blog" template, but every element of the visual identity — colors, typography, section rhythm, table styling — is a custom paste job into the Blot dashboard's Template editor. Five files, all versioned in the project repo so the theme can be rebuilt from scratch:

- **`cardinals-blot.css`** — the entire visual system (720 lines).
- **`cardinals-blot-head.html`** — the `<head>` metadata block: Open Graph tags, Twitter card meta, RSS auto-discovery, font preloads.
- **`cardinals-blot-header.html`** — the visible site header (Lankford Legends logo + Archives / About / RSS nav). Blot's naming is inverted from what you'd expect: `head.html` holds metadata, `header.html` holds the visible header.
- **`cardinals-blot-entries.html`** — the archive/listing page markup (post cards on the homepage and `/archives`).
- **`cardinals-blot-archives.html`** — the year-grouped archive index.

You paste each one into Blot dashboard → Template → Edit code → the correspondingly-named file.

### Design system

Three colors, defined as CSS variables at the top of the stylesheet:

```css
:root {
  --cardinal-red:  #C41E3A;   /* H1 post titles, inline links, table top accent */
  --navy:          #0C2340;   /* body text, H2/H3, header background */
  --yellow:        #FEDB00;   /* H2 underline only — kept rare so it reads intentional */
  --link:          #C41E3A;
  --link-hover:    #9B1830;
  --font-head:     "Roboto Slab", "Merriweather", Georgia, serif;
  --font-body:     "Inter", "Source Sans 3", system-ui, sans-serif;
  --font-mono:     "JetBrains Mono", "Fira Code", ui-monospace, monospace;
}
```

The palette is the historical Cardinals red/navy/yellow. Yellow is deliberately rare — it only appears as the underline beneath H2 section labels and in the W chip on the OG banner. Using it more would make it feel decorative; using it once per section makes it feel structural.

Roboto Slab for headings and Inter for body is a serif/sans pairing that reads as newsprint without being period-piece. Both are Google Fonts, preloaded from `head.html`.

### The kicker-over-headline heading pattern

The heading hierarchy is deliberately inverted from the CSS default: **H3 is larger than H2.** This is the classic newspaper "kicker over headline" pattern:

- **H2** — small (0.95rem), all-caps, navy, with a full-width yellow underline. Acts as a **department label** ("CARDINALS NOTEBOOK," "AROUND THE LEAGUE").
- **H3** — larger (1.35rem), italic navy. Acts as the **article headline** underneath the department label.

CSS:

```css
.entry h2 {
  font-family: var(--font-head);
  font-size: 0.95rem;
  text-transform: uppercase;
  color: var(--navy);
  border-bottom: 2px solid var(--yellow);
  padding-bottom: 0.2em;
  margin-top: 2em;
}

.entry h3 {
  font-family: var(--font-head);
  font-size: 1.35rem;
  font-style: italic;
  color: var(--navy);
  margin-top: 0.4em;   /* tighter than default so the headline hugs the kicker */
}

/* When H3 immediately follows H2, tighten the gap further */
.entry h2 + h3 { margin-top: 0.2em; }
```

This is the visual pattern that most makes the blog feel like a newspaper section instead of a Medium post. The writer prompt is aware of it — it uses H2 for section labels and H3 for player-specific or sub-beat headings, so the CSS just needs to render both correctly.

### Tables (box scores and win-probability tables)

The batter box has 12 columns, the pitcher box has 10, the line score has 14. On a mobile viewport the container is ~360px wide. The CSS solves this with per-table horizontal scroll and a sticky first column:

```css
.entry table {
  display: block;
  width: max-content;
  max-width: 100%;
  overflow-x: auto;
  overflow-y: hidden;
  border: 1px solid var(--border);
  border-top: 2px solid var(--cardinal-red);
  border-radius: 6px;
}

.entry th {
  background: var(--navy);
  color: #fff;
  font-weight: 600;
  white-space: nowrap;
}
```

`width: max-content` lets narrow tables (line scores, 4-column swing tables) shrink to fit their content instead of stretching to 100% with an empty rail on the right. `max-width: 100%` plus `overflow-x: auto` still triggers scroll on the wide box scores. The first column is `position: sticky` so player names stay visible while stats scroll.

The 2px red top border on every table is a small touch that ties the tables visually into the Cardinals palette without shouting.

### Header, footer, and metadata

The visible site header (`header.html`) is minimal — just the "Lankford Legends" wordmark and a three-item nav (Archives / About / RSS). No search, no tags cloud, no author bios. The pipeline produces one long post per day; there's nothing else to navigate.

The `<head>` block wires Open Graph and Twitter Card metadata to the auto-generated banner PNG via Blot's `{{#thumbnail.large}}` variable. That's what makes iMessage / Slack / social link previews show the rich card with score + W/L chip instead of falling back to the site avatar.

### Post-body typography

Italic text (`.entry em`) is repurposed for source citations — `*(Locked On Cardinals, July 10)*` renders in a subtle grey (`--subtle: #4A5568`) so the citation reads as attribution rather than emphasis. Bold is navy, matching body color, so it reads as a strong statement rather than a callout. Links are Cardinal red with a darker red hover.

The entire post body sits inside a 760px content column. Wider than a mobile-first blog, narrower than a corporate site — sized for the length of a beat-writer paragraph rather than a marketing landing page.

## Observability

A separate 4 AM job runs a verifier shell script that checks:

- Ingest log exists and reached its final marker.
- Cardinals daily local MD exists (hard FAIL).
- MLB roundup local MD exists (hard FAIL).
- Both Blot posts landed in the Dropbox folder (hard FAIL).
- Neither report was quarantined by the fact-checker (hard FAIL).

Any hard failure appends to a `verify_problems.log` and fires a macOS notification. The escalation from soft-warn to hard-fail on the report-present checks came after a six-day silent outage where the VSCode-bundled Claude CLI hung under launchd and no one noticed until we happened to look at the blog.

## The scheduling and cost model

**Scheduling** is macOS launchd — a plist under `~/Library/LaunchAgents/` that runs the pipeline shell script at 3 AM and the verifier at 4 AM. The Mac has to be on and awake at 3 AM; a `pmset` schedule handles the wake.

**Cost.** The Max 20x subscription is the entire variable cost. Approximate token budget per morning: writer + fact-checker for Cardinals ~200k in / 40k out; same for MLB roundup. Two or three surgical-edit retries land in the same envelope. No metered API spend. Blot is $4/month for the host. Dropbox is free tier. Total is ~$4/month plus the sunk-cost subscription.

## What a friend building this needs

If someone wants to replicate the pattern for another team or sport:

1. **A structured data source.** The whole quality bar depends on the fact-checker having a numeric ground truth. Sports have this in spades (Statcast, StatMuse, official stats APIs). Other domains — game recaps, financial newsletters — need to find their equivalent, and it needs to be JSON-parseable, not scraped prose.
2. **A second data source for cross-reference.** One source can be wrong; two agreeing is a strong signal. Baseball Reference vs Baseball Savant is our version; you'd want the equivalent in your domain.
3. **A subscription-based Claude entry point.** `claude -p` from the Claude Code CLI is the only reason this pipeline is affordable at daily-writer scale. The pattern works with API calls too, just budget for it.
4. **A Blot-shaped host.** The "drop a markdown file, get a blog post" primitive is what makes the publish step trivially scriptable. Any host with a folder-watcher integration works — Blot happens to be the cleanest one I've found. Ghost via its Admin API is another option; WordPress via a similar API pattern would work too.
5. **A fact-checker with an enumeration of hallucination classes.** Generic "check for accuracy" prompts don't work. The value comes from enumerating the specific categories where the model has hallucinated in the past, telling it exactly which data field grounds each category, and forcing structured-JSON output so the runner can act on the flags programmatically.
6. **A prompt that names its beat-writer influences and hard-forbids specific tics.** "Write in a beat-writer voice" gets you generic AP wire. Naming Bernie Miklasz and Derrick Goold and then enumerating every specific AI-cadence tic (em dashes, corrective contrast, false transitions, stat-per-sentence stuffing, WPA-in-prose) gets you something a fan can read without noticing it was written by a machine.
7. **A verifier that treats "missing output" as a hard failure.** The most valuable single component we added, in retrospect. Silent outages are catastrophic when the whole system is unattended overnight.
