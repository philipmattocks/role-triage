#!/usr/bin/env bash
set -euo pipefail

# Pull latest Role Triage updates, rebuild frontend if npm is available, and restart the macOS service.
# Usage:
#   ./scripts/update-macos-service.sh [profile_name]

PROFILE="${1:-chem}"
REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
UV_BIN="$(command -v uv || true)"
LABEL="com.role-triage.${PROFILE}"
PLIST_PATH="$HOME/Library/LaunchAgents/${LABEL}.plist"

cd "$REPO_DIR"
echo "Pulling latest updates..."
git pull --ff-only

if [[ -n "$UV_BIN" ]]; then
  echo "Syncing Python environment..."
  "$UV_BIN" sync
fi

if command -v npm >/dev/null 2>&1; then
  echo "Rebuilding frontend..."
  (cd "$REPO_DIR/frontend" && npm install && npm run build)
fi

if [[ -f "$PLIST_PATH" ]]; then
  echo "Restarting LaunchAgent (${LABEL})..."
  launchctl unload "$PLIST_PATH" >/dev/null 2>&1 || true
  launchctl load -w "$PLIST_PATH"
  echo "Updated and restarted!"
else
  echo "Updated repo. Run ./scripts/install-macos-service.sh ${PROFILE} to install auto-start."
fi
