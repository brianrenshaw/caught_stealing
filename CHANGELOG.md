# Changelog

All notable changes to Lankford Legends (fantasy baseball analysis app) are documented here.

Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

---

## [Unreleased]

### Changed — 2026-09-10: shared transcription core, one nightly job

- **Transcription now comes from `podcast_core`** (`~/Projects/podcast_core`),
  an editable path dependency shared with `~/Projects/leadership-summaries`.
  Both projects drove the same single-threaded MacWhisper app from separate,
  drifting copies of the same code. `scripts/podcast_transcriber.py` keeps its
  feeds, manifest, and markdown conventions; only the MacWhisper layer moved.
- **Inherited three fixes** this project never had:
  - Container sniffing. Some feeds serve M4A under a `.mp3` name, which made
    `mw transcribe` fail; MacWhisper is now handed a correctly-named hard link.
  - A browser `User-Agent` on feed and audio fetches. Some CDNs reject requests
    without one.
  - Segment timings, via `mw transcribe --format json`.
- **Timestamped transcripts added**, written to `data/content/timestamped/` as
  `YYYY-MM-DD — Title.md` with an `[HH:MM:SS]` marker per segment. These come
  from the same transcription pass, so they cost no extra time.
- **Scheduling merged.** `com.fantasybaseball.content-ingest` (3 AM) was
  unloaded and archived to `~/Projects/podcast_core/retired/`. The ingest now
  runs as stage one of `com.brianrenshaw.podcast-daily` at 1:00 AM, ahead of the
  leadership digest, so the two never compete for MacWhisper. A stage failure is
  logged without stopping the other stage. The 4 AM `verify-ingest` agent is
  unchanged and still runs after this.

---

## [1.1.0] — 2026-03-25

### Added
- **Intel-fed Analyze Lineup** — START/SIT recommendations now incorporate latest daily intel (roster sentiments, action items) from the content pipeline
- **Intel-fed Weekly Outlook** — narrative preview column now weaves in 5 intel sections (matchup preview, roster intel, projection divergences, trade signals, action items)
- **AI Features Guide** — comprehensive `docs/AI_FEATURES.md` documenting all 7 AI features, models, token budgets, data flows, and how intel feeds into real-time features

### Fixed
- **Buy Low / Sell High always empty** — points ranking path now computes xwOBA vs wOBA signals with batch queries
- **Buy/Sell empty state messages** — cards now explain when data will appear (regular season + Statcast data needed) instead of "Sync stats"

---

## [1.0.0] — 2026-03-25

### Added
- **Renamed to "Lankford Legends"** — all page titles, sidebar, mobile bar, login page, browser tabs
- **Fly.io deployment** — app live at fantasy-baseball-br.fly.dev with persistent SQLite volume, always-on machine, health checks, and HTTPS
- **Yahoo OAuth token persistence** — refreshed tokens auto-saved to persistent volume, survive restarts without re-authentication
- **Yahoo headless auth** — `YAHOO_ACCESS_TOKEN_JSON` secret + `capture_yahoo_token` script for server-side Yahoo API access
- **iPhone-optimized mobile layout** — viewport-fit=cover, safe area insets for Dynamic Island, 16px input font (prevents Safari zoom), tap highlight disabled, dvh viewport units
- **Touch-friendly tooltips** — tap to open, tap outside or × button to dismiss (fixes stuck tooltips on iOS)
- **Intel mobile dropdown** — mobile users see a dropdown report selector instead of the sidebar list; full-width report content below
- **Chat floating icon on mobile** — red circle visible on all screen sizes, respects safe area bottom inset
- **Sidebar touch targets** — larger nav items (py-3.5), more spacing (space-y-1.5), bigger icons (w-5 h-5) on mobile
- **Responsive tables** — trades and league standings hide less-important columns on mobile, tighter cell padding
- **Responsive Stats Explorer** — search bar full-width on mobile, filter controls wrap, Plotly toolbar hidden on small screens
- **Daily content Fly sync** — `daily_content_ingest.sh` auto-uploads new reports to Fly volume after each overnight run
- **Configurable deployment settings** — CORS origins, cache dir, data dir, content dir, headless mode via environment variables

### Changed
- Dashboard header cleaned up for mobile — title on its own line, season selector moved to sync buttons row
- League dashboard scoring reference stacks single-column on mobile
- Trades table shows only Player, Steamer, Surplus, and Add on mobile (Pos, Rank, App Proj, Actual hidden)
- League standings hides "This Week (Actual)" and "vs" columns on mobile
- Chart containers use shorter height (240px) on mobile
- Table row padding increased on mobile (8px vs 5px) for better touch targets

### Fixed
- **Intel tab empty on Fly.io** — path mismatch fixed via `content_dir` config setting (`CONTENT_DIR=/data/content`)
- **Intel refresh timeout** — updated estimate from "30 seconds" to "2-3 minutes (Claude Opus)"
- **Buy Low / Sell High always empty** — points ranking path now computes xwOBA vs wOBA signals; improved empty state messages explaining when data will appear
- **Tooltips stuck on iPhone** — added touchstart dismiss listener + close button + scroll-to-dismiss
- **Plotly toolbar overlap** — hidden on mobile via CSS

---

## 2026-03-24

### Added
- **Cardinals CSS design system** — Midnight Navy structure, Cardinal Red accents, Roboto Slab editorial typography, warm pink hover states, SVG Heroicon sidebar nav, shadow-based card system, Cardinals badge system (ADD/DROP/WATCH/STREAM), reusable Jinja2 component macros
- **Projection Analysis tab** — weekly accuracy tracking (Yahoo vs app projections), league-wide MAE, per-team predictability rankings, automated markdown accuracy reports
- **League Points dashboard revamp** — standings with live scoreboard, league-wide weekly snapshots, integrated with projection analysis
- **Sortable tables everywhere** — shared `table-sort.js` with click-to-sort, search/filter, and fetch-and-append for surfacing unlisted players
- **Stats Explorer overhaul** — dropdown stat selectors, distribution comparison overlay, player spotlight panel (rolling trends, percentile bars, radar chart), click-to-spotlight from charts, roster filter (FA/rostered/my team/all)
- **Content intelligence pipeline** — RSS blog ingester (FanGraphs, Pitcher List, RotoWire), podcast downloader (CBS, FantasyPros, Locked On, In This League) to MacWhisper watch folder, transcript collector with filesystem watcher, Claude Opus daily analysis with per-player metadata tables and source citations
- **Intel tab** — browse daily/weekly AI-generated briefings with section navigation, on-demand refresh, Obsidian-compatible markdown output with TOC directives
- **launchd automation** — 3 AM daily content ingest + transcript watcher daemon
- Fantasy team ownership displayed across all search results and player tables
- Keyboard arrow navigation on all search dropdowns
- "Look for" guidance on every stat display across all pages
- Enriched stat tooltips with fantasy relevance, good/avg/bad ranges, and direction hints

### Changed
- Plotly charts use white backgrounds with Cardinals color series
- Dark navy tooltips with white text
- Navy sync buttons, Cardinal Red for AI-powered buttons

### Fixed
- Obsidian directive cleanup in markdown rendering

---

## 2026-03-23

### Added
- **Advanced analytics** — xwOBA, ISO, Barrel%, K%, Sprint Speed, xERA, SIERA, GB%, HR/FB%, gmLI on projections page with show/hide toggle
- **Dashboard matchup analysis** — weekly H2H with Yahoo projected, app projected, and actual points; player-by-player breakdown with per-category stats
- **Matchup quality model** — four-layer system: opposing pitcher quality (SIERA + K%/BB%), team offense (wRC+), park factors with home-park neutralization, regressed platoon splits per Tango's The Book
- **Weekly waiver projections** — period dropdown (ROS/This Week/Next Week), two-start pitcher detection, reliever role/opportunity badges, closer vacancy detection, Statcast breakout indicators
- **Dashboard lineup optimizer** — matchup-adjusted projections with PuLP optimizer swap suggestions and AI start/sit analysis
- **Weekly Outlook** — narrative analyst column with H2H matchup preview, standings context, schedule/weather, Cardinals Corner, Ithilien Watch
- **Steamer ROS projections** — primary projection source with regression; dual columns (Steamer + App Proj) in waiver table
- **AI content rendering** — marked.js for markdown, Copy (rich text clipboard) and Email (mailto) buttons on all analysis partials
- Multi-position eligibility from Yahoo for optimizer accuracy
- Injury integration via MLB Official Injury Report with DTD/IL badges
- Game context in AI prompts: venues, park factors, weather, probable starters
- Markdown rendering for chat assistant responses

### Changed
- Weekly Outlook uses professional ESPN/Athletic voice (removed Galactic Empire theming)
- Dual projections: Yahoo + app-calculated with discrepancy analysis
- Fantasy team tags on all player mentions, e.g. (Empire), (Ithilien), (FA)
- Lower sync cooldown from 5 minutes to 1 minute
- ROS projection rewritten to use actual stats × remaining games ÷ 162

### Fixed
- Empty waiver results: added season fallback, free-agent filter, per-player error handling
- Projection inflation in waiver scoring
- Duplicate row errors for two-way players (filter StatcastSummary by player_type)
- Spring training games counted in weekly projections (filter game_type=R)
- Reliever IP overestimation (use actual appearance rate, not flat 0.7/game)
- Batting stats loader missing ISO, BABIP, K%, BB%, WAR columns
- First-click HTMX bug on AI content partials
- Template copy/email button scoping

---

## 2026-03-22

### Added
- **Initial project setup** — FastAPI + Jinja2 + HTMX + Tailwind CSS + Plotly.js + SQLite, Yahoo Fantasy API integration via yfpy, pybaseball for FanGraphs/Statcast, MLB-StatsAPI for live data, PuLP optimizer, APScheduler, diskcache, Claude AI assistant
- **Dashboard** — team overview, standings, roster summary, sync controls
- **Roster page** — full roster display with lineup positions
- **Trade analyzer** — VORP-based trade calculator with z-score method, search autocomplete + player chips UI
- **Waiver wire** — composite scoring with recommendations
- **Stats Explorer** — scatter plots, distributions, histograms with Plotly.js; statcast data, luck chart (xwOBA vs wOBA), season selector, player highlight search
- **Projections page** — Steamer + ZiPS + ATC blended consensus projections
- **Matchups page** — head-to-head matchup views
- **Player comparison tool** — Baseball Savant-style side-by-side with 7 tabs (Overview percentile bars, Stat Table, Projections, Trends, Splits, Radar Chart), HTML5 drag-and-drop, URL-shareable comparisons, localStorage dock
- **Clickable player popups** — modal with full batting/pitching stats and Statcast metrics, per-season browsing
- **Info tooltip system** — ⓘ icons on every stat column header with definitions, benchmarks, and fantasy relevance
- **Multi-season sync** — dropdown to bulk-load historical data across multiple years
- **AI chat assistant** — Claude-powered sidebar chat for fantasy advice
- **ETL pipeline** — Yahoo sync, FanGraphs/Statcast stats, projection blending, scheduled via APScheduler
- **Cross-platform player ID mapping** — Yahoo, FanGraphs, MLBAM, Baseball Reference
- User Guide documentation

### Fixed
- Stats Explorer statcast column mappings (est_ba→xba, est_slg→xslg, est_woba→xwoba)
- MultipleResultsFound error in comparable players query
- Trade values always showing "fair" (season mismatch fix)
- XSS vulnerabilities via data attributes + tojson filter
- N+1 query issues in player profiles (14→3 queries)
- Plotly memory leaks (purge before newPlot)

### Security
- Restricted CORS origins
- Input validation bounds on all form inputs
- Added DB indexes on player_id/season across all models
