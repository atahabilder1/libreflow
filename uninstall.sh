#!/usr/bin/env bash
# Remove LibreFlow. Your config is kept unless you pass --purge.
# Downloaded Whisper models stay in ~/.cache/huggingface (shared with other tools).
set -euo pipefail

DATA="${XDG_DATA_HOME:-$HOME/.local/share}/libreflow"
CONF_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/libreflow"
UNIT="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user/libreflow.service"

if [ -f "$UNIT" ]; then
    systemctl --user disable --now libreflow.service || true
    rm -f "$UNIT"
    systemctl --user daemon-reload
fi
rm -rf "$DATA"
rm -f "$HOME/.local/bin/libreflow"

if [ "${1:-}" = "--purge" ]; then
    rm -rf "$CONF_DIR"
    echo "LibreFlow removed, including config."
else
    echo "LibreFlow removed. Config left in $CONF_DIR (use --purge to delete it)."
fi
