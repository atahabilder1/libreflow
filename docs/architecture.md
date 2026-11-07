# Architecture

LibreFlow is a single Python process with three threads doing real work and
the GTK main loop owning all state.

| Module | Job |
|---|---|
| `cli.py` | Argument parsing, logging, config loading |
| `config.py` | TOML config → `Config` dataclass, with validation |
| `hotkeys.py` | Global key/mouse listener (X RECORD), Caps Lock remapping |
| `recorder.py` | Mic capture via PortAudio; silence detection for the release tail |
| `transcriber.py` | faster-whisper wrapper: device selection, gain, prompts, hallucination filter |
| `typer.py` | Serialized typing with xdotool; active-window lookup |
| `overlay.py` | GTK popup with the animated level meter |
| `app.py` | The state machine that connects all of the above |

## Threads

- **Main (GTK)**: owns all state. Hotkey events, mouse clicks and audio
  levels are posted here with `GLib.idle_add`; timers (hold delay, release
  tail polling, overlay hide) run here too. Keeping state on one thread avoids
  locks in the state machine.
- **Key listener**: blocks in `record_enable_context` and forwards events.
- **PortAudio callback**: appends 100 ms chunks and their RMS to the
  recorder's buffer (the only lock-protected structure).
- **Transcription worker**: one per dictation; decodes and feeds the typer.
- **Typer**: drains a queue and runs one `xdotool type` at a time.

## One dictation, step by step

1. **Key down.** If no dictation is in progress, the mic opens immediately
   and a hold timer starts (0.35 s for Caps Lock by default).
2. **Hold reached.** The press counts as dictation: the overlay appears near
   the pointer. Audio captured during the hold delay is kept, so the first
   word isn't lost. If any other key is pressed during the hold (Alt+Tab), or
   the key is released early, the audio is discarded; a released Caps Lock is
   re-sent as a real Caps Lock tap.
3. **Key up.** Recording continues. Every 50 ms the last two chunks are
   compared to a threshold a quarter of the way from this recording's noise
   floor (15th percentile RMS) to its speaking level (90th percentile). Two
   quiet chunks, or one second, ends the recording. Pressing the key again
   during this window resumes the same recording.
4. **Decode.** Audio is peak-normalized (gain capped at 20×) and passed to
   faster-whisper with Silero VAD, a language-specific prompt plus the user's
   vocabulary, and `condition_on_previous_text` so recordings longer than
   Whisper's 30 s window keep context. Segments with high no-speech
   probability *and* low log-probability are dropped as hallucinations.
5. **Type.** Each segment is queued as soon as it's decoded. If this
   dictation is going into the same X window as the previous one, and the
   user hasn't typed or clicked since, a leading space is added.

## Telling our keystrokes from the user's

xdotool's synthetic key events show up in the RECORD stream like real ones.
Auto-spacing needs to know whether *the user* typed since the last
dictation, so the typer reports itself busy while anything is queued and for
600 ms after the last character, and key events in that window are ignored.

## Why X11 only

Global input observation (RECORD) and synthetic typing (XTEST via xdotool)
are both X11 features. Wayland deliberately blocks both for security; a port
would read keys from `/dev/input` via evdev (needs the `input` group) and
type through `ydotool` or an input-method protocol.
