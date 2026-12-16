#!/usr/bin/env bash
set -euo pipefail

# Install Role Triage as a macOS background LaunchAgent that starts automatically on login.
# Usage:
#   ./scripts/install-macos-service.sh [profile_name] [port]
# Example:
#   ./scripts/install-macos-service.sh chem 8000

PROFILE="${1:-chem}"
PORT="${2:-8000}"
REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
UV_BIN="$(command -v uv || true)"

if [[ -z "$UV_BIN" ]]; then
  echo "Error: 'uv' is not installed or not in PATH."
  echo "Install it first: curl -LsSf https://astral.sh/uv/install.sh | sh"
  exit 1
fi

if [[ ! -f "$REPO_DIR/.env" ]]; then
  echo "Creating .env from .env.example (remember to add your OPENROUTER_API_KEY)..."
  cp "$REPO_DIR/.env.example" "$REPO_DIR/.env"
fi

# Ensure dependencies are installed and frontend bundle exists
echo "Syncing Python dependencies with uv..."
(cd "$REPO_DIR" && "$UV_BIN" sync)

if [[ ! -f "$REPO_DIR/frontend/dist/index.html" ]]; then
  if command -v npm >/dev/null 2>&1; then
    echo "Building frontend bundle..."
    (cd "$REPO_DIR/frontend" && npm install && npm run build)
  else
    echo "Warning: frontend/dist/index.html is missing and npm is not installed."
    echo "Run 'cd frontend && npm install && npm run build' before opening the app."
  fi
fi

LABEL="com.role-triage.${PROFILE}"
PLIST_DIR="$HOME/Library/LaunchAgents"
PLIST_PATH="$PLIST_DIR/${LABEL}.plist"
LOG_DIR="$HOME/Library/Logs/RoleTriage"
mkdir -p "$PLIST_DIR" "$LOG_DIR"

cat > "$PLIST_PATH" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>${LABEL}</string>
  <key>WorkingDirectory</key>
  <string>${REPO_DIR}</string>
  <key>ProgramArguments</key>
  <array>
    <string>${UV_BIN}</string>
    <string>run</string>
    <string>role-triage</string>
    <string>--profile</string>
    <string>${PROFILE}</string>
    <string>--port</string>
    <string>${PORT}</string>
  </array>
  <key>EnvironmentVariables</key>
  <dict>
    <key>ROLE_TRIAGE_PROFILE</key>
    <string>${PROFILE}</string>
    <key>ROLE_TRIAGE_PORT</key>
    <string>${PORT}</string>
    <key>PATH</key>
    <string>/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:${HOME}/.local/bin:${HOME}/.cargo/bin</string>
  </dict>
  <key>RunAtLoad</key>
  <true/>
  <key>KeepAlive</key>
  <true/>
  <key>StandardOutPath</key>
  <string>${LOG_DIR}/${PROFILE}.out.log</string>
  <key>StandardErrorPath</key>
  <string>${LOG_DIR}/${PROFILE}.err.log</string>
</dict>
</plist>
EOF

# Reload LaunchAgent
launchctl unload "$PLIST_PATH" >/dev/null 2>&1 || true
launchctl load -w "$PLIST_PATH"

echo ""
echo "Installed & started Role Triage (${PROFILE})!"
echo "  URL:  http://127.0.0.1:${PORT}"
echo "  Logs: ${LOG_DIR}/${PROFILE}.out.log"
echo "  Stop: launchctl unload ${PLIST_PATH}"
