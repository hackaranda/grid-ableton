#!/bin/bash
# Grid Ableton: install the code from this project where Live and Grid Editor read it.
# SPDX-License-Identifier: GPL-3.0-or-later
#
# This folder is the source. The copies in Live's User Library and in grid-userdata are
# overwritten on every run: never edit them.
#
#   ./deploy.sh            install
#   ./deploy.sh --dry-run  show what would change, change nothing
#
# The default folders are macOS's. Override them if yours are elsewhere, e.g.
#   LIVE_DIR="/path/to/User Library/Remote Scripts/Grid_Ableton" GRID_DIR="/path/to/configs" ./deploy.sh
#
# After running it:
#   - Remote Script changed -> in Live, Settings > Link, Tempo & MIDI: set the Grid_Ableton
#                              control surface to None, then back (or restart Live; changes
#                              to __init__.py always need a restart).
#   - Profiles changed      -> in Grid Editor load "Grid Ableton EN16" / "VSN1L" / "VSN1R"
#                              on each module and press Store.
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
LIVE_DIR="${LIVE_DIR:-$HOME/Music/Ableton/User Library/Remote Scripts/Grid_Ableton}"
GRID_DIR="${GRID_DIR:-$HOME/Documents/grid-userdata/configs}"

DRY=""
if [ "${1:-}" = "--dry-run" ]; then
    DRY="--dry-run"
    echo "Dry run: nothing is changed."
fi

# 1. The script writes each plugin's parameter dump inside Live's copy (dumps/). Bring new or
#    updated dumps back here first, so the project keeps them.
echo "== Parameter dumps: Live -> project"
mkdir -p "$HERE/dumps"
if [ -d "$LIVE_DIR/dumps" ]; then
    rsync -a --update --itemize-changes $DRY "$LIVE_DIR/dumps/" "$HERE/dumps/"
fi

# 2. Remote Script -> Live. --delete removes files that no longer exist in the project; the
#    excluded dumps/ and __pycache__/ in Live's copy are left alone.
echo "== Remote Script: project -> $LIVE_DIR"
mkdir -p "$LIVE_DIR"
rsync -a --delete --itemize-changes $DRY \
    --exclude dumps --exclude __pycache__ --exclude .DS_Store \
    "$HERE/remote_script/Grid_Ableton/" "$LIVE_DIR/"

# 3. Grid Editor profiles, generated from grid/make_profiles.py (keeps each profile's id).
echo "== Grid profiles: generated into $GRID_DIR"
if [ -n "$DRY" ]; then
    echo "(skipped in a dry run)"
else
    mkdir -p "$GRID_DIR"
    python3 -I "$HERE/grid/make_profiles.py" "$GRID_DIR"
fi

echo "Done."
