# Changelog

## 0.1.0 (2026-11-07)

First public release.

- Push-to-talk dictation on configurable keys, one language per key
- Local transcription with faster-whisper; large-v3 on GPU, small on CPU,
  automatic fallback when CUDA isn't usable
- Pre-roll capture from key-down and a silence-aware release tail
- Ordered, segment-by-segment typing via xdotool
- Automatic space between consecutive dictations in the same window
- Floating level-meter overlay that follows the mouse across monitors
- TOML config, custom vocabulary, mic selection
- `install.sh` / `uninstall.sh` with a systemd user service
