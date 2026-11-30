#!/bin/bash
# Daily content ingestion for the Lankford Legends blog (Blot).
# 1. Fetches blog articles from RSS feeds
# 2. Downloads + transcribes podcast episodes via the MacWhisper CLI (the fantasy
#    podcasts too: their non-fantasy segments feed the Cardinals report)
# 3. Writes the Cardinals daily report and the MLB roundup, each published to Blot
# Designed to be run by launchd at 3 AM.
#
# 2026-11-29: the fantasy side is retired. The Yahoo league sync, the fantasy
# report, its PDF and Readdle copy, and the upload to the Fly app are gone, and
# the Fly app (fantasy-baseball-br) is stopped.

set -euo pipefail

PROJECT_DIR="/Users/brianrenshaw/Projects/fantasy_baseball_br"
LOG_DIR="$PROJECT_DIR/data/content/logs"
LOG_FILE="$LOG_DIR/ingest_$(date +%Y-%m-%d).log"

mkdir -p "$LOG_DIR"

exec > >(tee -a "$LOG_FILE") 2>&1

echo "=========================================="
echo "Content ingest started: $(date)"
echo "=========================================="

cd "$PROJECT_DIR"

# Step 1: Fetch blog articles (last 2 days to catch anything missed)
echo ""
echo "--- Blog Ingest ---"
uv run python -m scripts.blog_ingest --days 2 --max-articles 10 || {
    echo "WARNING: Blog ingest failed"
}

# Step 2: Download + transcribe podcast episodes via MacWhisper CLI.
# Sweeps pending/ so any leftover audio from a prior failed run also gets processed.
echo ""
echo "--- Podcast Download + Transcribe ---"
uv run python -m scripts.podcast_transcriber --days 2 --max-episodes 5 || {
    echo "WARNING: Podcast downloader/transcriber failed"
}

ANALYSIS_DIR="$PROJECT_DIR/data/content/analysis"
TODAY=$(date +%Y-%m-%d)

# Step 3: Generate the Cardinals daily report (published to Blot inside the script).
# Pulls Cardinals-specific blogs/podcasts + yesterday's MLB postgame Statcast data.
echo ""
echo "--- Cardinals Daily Report ---"
uv run python -m scripts.cardinals_daily_report || {
    echo "WARNING: Cardinals daily report generation failed"
}

# Step 4: League-wide MLB roundup. Ships to Blot only (Posts/MLB/ subfolder).
# Non-fatal — a Savant outage here shouldn't kill the rest of the pipeline.
echo ""
echo "--- MLB Daily Roundup ---"
uv run python -m scripts.mlb_daily_roundup || {
    echo "WARNING: MLB daily roundup generation failed"
}

echo ""
echo "=========================================="
echo "Content ingest finished: $(date)"
echo "=========================================="
