#!/usr/bin/env bash
# start_headless_gui.sh
# Starts a headless X11 display, VNC server, and noVNC web client, then runs the Python GUI app.
#
# Usage:
#   ./start_headless_gui.sh
#
# After running, open the forwarded port (typically 6080) in your browser.

set -euo pipefail

DISPLAY_NUMBER=99
VNC_PORT=5901
NOVNC_PORT=6080
XVFB_RESOLUTION="1920x1080x24"

# Ensure required binaries exist
for cmd in Xvfb x11vnc websockify; do
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "ERROR: $cmd is not installed. Please install it before running this script." >&2
    exit 1
  fi
done

export DISPLAY=:$DISPLAY_NUMBER

# Start Xvfb if not already running on this display
if ! xdpyinfo -display "$DISPLAY" >/dev/null 2>&1; then
  echo "Starting Xvfb on display $DISPLAY ($XVFB_RESOLUTION)..."
  Xvfb "$DISPLAY" -screen 0 "$XVFB_RESOLUTION" &
  XVFB_PID=$!
  # Wait for X server to be ready
  for i in {1..10}; do
    if xdpyinfo -display "$DISPLAY" >/dev/null 2>&1; then
      break
    fi
    sleep 0.5
  done
  if ! xdpyinfo -display "$DISPLAY" >/dev/null 2>&1; then
    echo "Failed to start Xvfb on display $DISPLAY" >&2
    exit 1
  fi
else
  echo "Xvfb already running on display $DISPLAY"
  XVFB_PID=0
fi

# Start x11vnc
echo "Starting x11vnc on port $VNC_PORT..."
# -noxdamage and -noxfixes tend to work better with virtual framebuffers.
x11vnc -display "$DISPLAY" -nopw -forever -shared -noxdamage -noxfixes -nowf -nowcr \
  -ncache 10 -ncache_cr -rfbport "$VNC_PORT" >/tmp/x11vnc.log 2>&1 &
X11VNC_PID=$!

# Start websockify/noVNC
echo "Starting noVNC (websockify) on port $NOVNC_PORT..."
websockify --web=/usr/share/novnc "$NOVNC_PORT" localhost:"$VNC_PORT" >/tmp/websockify.log 2>&1 &
WEBSOCKIFY_PID=$!

cleanup() {
  echo "\nStopping services..."
  kill -TERM "$WEBSOCKIFY_PID" 2>/dev/null || true
  kill -TERM "$X11VNC_PID" 2>/dev/null || true
  if [[ $XVFB_PID -ne 0 ]]; then
    kill -TERM "$XVFB_PID" 2>/dev/null || true
  fi
}
trap cleanup EXIT

# Print connection info
echo ""
echo "Headless display started on $DISPLAY"
echo "VNC server listening on port $VNC_PORT"
echo "noVNC available on port $NOVNC_PORT"
echo "Use the Codespaces forwarded port URL (or 127.0.0.1:$NOVNC_PORT) to access the GUI."
echo "When the noVNC page loads, click Connect (or use ?autoconnect=1 in the URL)."
echo ""

# Run the main application
python3 main.py
