# LibreFlow

Open-source voice keyboard for Linux. Hold a key, talk, let go, and the text
is typed into whatever window has focus: terminal, browser, editor, chat.

Speech recognition runs locally with OpenAI's Whisper (through
[faster-whisper](https://github.com/SYSTRAN/faster-whisper)), so no audio
leaves your machine and it works offline once the model is downloaded.

<p align="center"><img src="docs/overlay.png" width="230" alt="Recording overlay"></p>

I wrote this because the good dictation apps (Superwhisper, Wispr Flow,
MacWhisper) are Mac/Windows only, and the Linux options I tried either needed
a cloud API or felt clumsy for everyday typing. I use LibreFlow daily for
English and Bengali.

## Features

- **Push-to-talk on any key.** Caps Lock by default; a quick tap still toggles
  Caps Lock normally. Bind more keys for other languages (I use Left Alt for
  Bengali).
- **Doesn't clip your words.** The mic opens the instant the key goes down,
  and after you let go it keeps listening until you actually stop talking
  (up to a second), so early releases don't cut off the last word.
- **Types as it decodes.** Text is typed segment by segment while Whisper is
  still working on the rest.
- **Spacing between dictations.** Dictate two sentences in a row into the same
  window and they get a space between them. Typing or clicking in between
  resets this.
- **Small overlay** that appears next to the mouse pointer, on whichever
  monitor it's on, and shows a live level meter while you talk.
- **GPU or CPU.** Uses large-v3 on an NVIDIA GPU and falls back to a smaller
  model on CPU.
- **Custom vocabulary** for names and jargon Whisper tends to misspell.
- 99 languages (whatever Whisper supports), per hotkey or auto-detected.

## Requirements

- Linux with an **X11** session. Wayland isn't supported yet (see below).
  On Ubuntu, choose "Ubuntu on Xorg" on the login screen.
- Python 3.10+
- Debian/Ubuntu packages (installed by `install.sh`): `python3-venv`,
  `python3-gi`, `python3-gi-cairo`, `gir1.2-gtk-3.0`, `libportaudio2`,
  `xdotool`, `x11-xserver-utils`
- **For GPU speed:** an NVIDIA GPU with ~5 GB free VRAM for large-v3, a recent
  driver and CUDA 12. The installer checks the GPU and pulls in cuBLAS/cuDNN
  wheels if they're missing.
- **Without a GPU:** works on CPU with the `small` model. It's slower and a
  bit less accurate than large-v3; pick `base` or `tiny` for older machines.
- Disk: ~3 GB for large-v3, ~500 MB for small (downloaded on first start into
  `~/.cache/huggingface`).

Tested on Ubuntu 24.04 (GNOME on Xorg) with an RTX A6000.

## Install

```sh
git clone https://github.com/atahabilder1/libreflow.git
cd libreflow
./install.sh
```

The installer checks your GPU, then walks you through a short setup:

```
1. Your machine
  GPU:  NVIDIA RTX A6000, 45 GB (44 GB free), usable
  CPU:  24 threads    RAM: 62 GB    Session: x11

2. Languages
  Language for Caps Lock [en]:
  Add a second language on Left Alt? (y/N): y
  Language for Left Alt [bn]:

3. Model
   #  model                 size  speed        accuracy   notes
   1  tiny                 75 MB  fastest      low        testing, very old machines
   2  base                145 MB  very fast    fair       older CPUs
   3  small               480 MB  fast         good       best CPU choice
   4  medium              1.5 GB  medium       very good
   5  large-v3-turbo      1.6 GB  very fast    excellent  near large-v3 quality, ~4x faster
   6  large-v3            3.1 GB  slowest      best       most accurate  <- recommended
  Choose a model number [6]:

4. Microphone
    0  HDA Intel PCH: ALC3246 Analog (hw:0,0)
    6  Logitech Webcam C930e: USB Audio (hw:1,0)
  Device number or name (Enter = system default):
  Test it now? Speak for 4 seconds (Y/n):
  [##########################              ]
  Sounds good.
```

It downloads the model you picked, writes `~/.config/libreflow/config.toml`,
and starts a systemd user service so LibreFlow runs at login. Everything
lives in your home directory (`~/.local/share/libreflow`, `~/.local/bin`);
the only thing that needs sudo is installing missing apt packages.

Re-run the questions any time with `libreflow setup`. Use
`./install.sh --no-service` if you'd rather start LibreFlow yourself.

To update: `git pull && ./install.sh`. To remove: `./uninstall.sh`
(add `--purge` to delete your config too).

## Usage

Hold **Caps Lock**, speak, release. That's it.

```
libreflow                 run in the foreground
libreflow setup           guided setup (hardware check, model, languages, mic)
libreflow models          list models; marks the recommended and downloaded ones
libreflow use <model>     switch model (downloads it if needed, restarts the service)
libreflow mics            list input devices
libreflow check           validate the config
libreflow -v              debug log: per-segment confidence and timings

journalctl --user -u libreflow -f      log of the background service
systemctl --user restart libreflow     restart after editing the config
```

## Choosing a model

`libreflow setup` and `libreflow models` recommend one based on your
hardware. The rule of thumb:

| Your machine | Recommended | Why |
|---|---|---|
| NVIDIA GPU, 6 GB+ free VRAM | `large-v3` | Best accuracy, still fast on GPU |
| NVIDIA GPU, 4-6 GB free | `large-v3-turbo` (or `distil-large-v3.5` for English only) | Close to large-v3, much lighter |
| Small GPU or CPU, 8+ cores | `small` | Good accuracy with acceptable latency |
| Older CPU | `base` | Keeps dictation responsive |

English-only models are hidden when one of your hotkeys uses another
language. Switching is one command, e.g. `libreflow use large-v3-turbo`.

## Configuration

`~/.config/libreflow/config.toml`. Everything is optional; see
[config.example.toml](config.example.toml) for all options with comments.
A few common ones:

```toml
[model]
name = "large-v3"          # or small, medium, distil-large-v3, ...

[audio]
microphone = "Jabra"       # part of a device name from --list-mics

[typing]
delay_ms = 20              # slower = easier to read along

[vocabulary]
words = ["LibreFlow", "Kubernetes", "Tahabilder"]

[[hotkey]]
key = "caps_lock"
language = "en"

[[hotkey]]
key = "left_alt"
language = "bn"
hold = 0.5                 # longer hold so Alt+Tab never triggers it
```

## How it works

```
 key down ──► mic opens (buffering) ──► hold delay passes ──► overlay shown
                                                                  │
 key up ──► keep recording until ~200 ms of quiet (max 1 s) ◄─────┘
                │
                ▼
       faster-whisper (VAD, beam search, vocabulary prompt)
                │  segments, as they're decoded
                ▼
       typing queue ──► xdotool types into the focused window
```

- Key events come from the X RECORD extension, which observes input without
  grabbing it, so other apps keep working normally.
- "Quiet" is relative to each recording's own noise floor and speaking level,
  which makes the release tail work the same with a headset or a webcam mic.
- Everything is typed through one queue. Starting a typing process per
  segment without waiting interleaves the letters of long dictations (this
  was the first bug I hit).

More detail in [docs/architecture.md](docs/architecture.md).

## Troubleshooting

**Nothing happens when I hold Caps Lock.** Check the log
(`journalctl --user -u libreflow -f`). If you're on Wayland, switch to an
X11 session.

**Text is typed in the wrong place or with missing characters.** Some apps
drop synthetic keystrokes that arrive too fast; raise `[typing] delay_ms`.

**Words come out wrong.** A close microphone (headset) makes the biggest
difference. Add names and jargon to `[vocabulary]`. Run with `-v` to see
Whisper's confidence per segment.

**"GPU load failed ... falling back to CPU".** The CUDA libraries aren't
found. Re-run `./install.sh`; it tests the GPU and installs cuBLAS/cuDNN if
needed.

**Caps Lock is stuck as a non-toggling key after a crash.** Run
`xmodmap -e "keycode 66 = Caps_Lock" -e "add Lock = Caps_Lock"`.

## Limitations and plans

- X11 only. Wayland needs a different approach for both global key listening
  and typing (likely `evdev` + `ydotool` or the input-method portal).
- Text is typed when you finish speaking, not live while you talk.
- Typing uses xdotool, which can mangle complex scripts in a few apps; a
  clipboard-paste mode is planned as an option.
- Planned: Wayland support, a tray icon, optional LLM cleanup of filler
  words, and fine-tuning Whisper on your own voice.

## Credits

- [OpenAI Whisper](https://github.com/openai/whisper), the speech model
- [faster-whisper](https://github.com/SYSTRAN/faster-whisper) /
  [CTranslate2](https://github.com/OpenNMT/CTranslate2) for fast inference
- [xdotool](https://github.com/jordansissel/xdotool)

## License

MIT. See [LICENSE](LICENSE).
