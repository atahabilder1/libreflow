#!/usr/bin/env bash
# Record a demo GIF of the screen the mouse pointer is on.
#
#   scripts/record-demo.sh [seconds] [output]
#
# Put a text editor or chat box on that screen, run this, and dictate
# when the countdown ends. Needs ffmpeg and xdotool.
set -euo pipefail

SECS="${1:-20}"
OUT="${2:-$(cd "$(dirname "$0")/.." && pwd)/docs/demo.gif}"
FPS=12
WIDTH=960

eval "$(xdotool getmouselocation --shell)"   # sets X and Y
read -r W H MX MY < <(xrandr --listmonitors | awk -v x="$X" -v y="$Y" 'NR>1 {
    split($3, a, /[\/x+]/)   # 1920/527x1080/296+1920+0
    w=a[1]; h=a[3]; ox=a[5]; oy=a[6]
    if (x>=ox && x<ox+w && y>=oy && y<oy+h) { print w, h, ox, oy; exit }
}')

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

for i in 3 2 1; do printf '\rRecording %sx%s screen in %s... ' "$W" "$H" "$i"; sleep 1; done
printf '\rRecording for %ss - dictate now.        \n' "$SECS"

ffmpeg -loglevel error -y -f x11grab -draw_mouse 1 -framerate "$FPS" \
    -video_size "${W}x${H}" -i "${DISPLAY}+${MX},${MY}" -t "$SECS" \
    -c:v libx264 -preset ultrafast -crf 18 "$TMP/raw.mp4"

echo "Converting to GIF..."
ffmpeg -loglevel error -y -i "$TMP/raw.mp4" \
    -vf "fps=$FPS,scale=$WIDTH:-1:flags=lanczos,palettegen=stats_mode=diff" "$TMP/palette.png"
ffmpeg -loglevel error -y -i "$TMP/raw.mp4" -i "$TMP/palette.png" \
    -lavfi "fps=$FPS,scale=$WIDTH:-1:flags=lanczos[v];[v][1:v]paletteuse=dither=sierra2_4a" "$OUT"

echo "Saved $OUT ($(du -h "$OUT" | cut -f1))"
