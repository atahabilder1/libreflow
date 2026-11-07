"""Interactive first-run setup and model management (`libreflow setup`,
`libreflow models`, `libreflow use`)."""

from __future__ import annotations

import shutil
import subprocess
import sys
import time

from libreflow import config, hardware, models
from libreflow.config import Config, Hotkey

BOLD = "\033[1m" if sys.stdout.isatty() else ""
DIM = "\033[2m" if sys.stdout.isatty() else ""
RESET = "\033[0m" if sys.stdout.isatty() else ""

LANGUAGES = {
    "en": "English", "bn": "Bengali", "hi": "Hindi", "es": "Spanish", "fr": "French",
    "de": "German", "zh": "Chinese", "ar": "Arabic", "pt": "Portuguese", "ru": "Russian",
    "ja": "Japanese", "ko": "Korean", "ur": "Urdu", "auto": "detect automatically",
}


def ask(prompt: str, default: str = "") -> str:
    suffix = f" [{default}]" if default else ""
    try:
        answer = input(f"{prompt}{suffix}: ").strip()
    except EOFError:
        answer = ""
    return answer or default


def yes(prompt: str, default: bool = True) -> bool:
    answer = ask(prompt + (" (Y/n)" if default else " (y/N)")).lower()
    return default if not answer else answer.startswith("y")


def heading(text: str) -> None:
    print(f"\n{BOLD}{text}{RESET}")


# -- models -----------------------------------------------------------------

def is_downloaded(name: str) -> bool:
    from faster_whisper.utils import download_model

    try:
        download_model(name, local_files_only=True)
        return True
    except Exception:
        return False


def download(name: str) -> None:
    from faster_whisper.utils import download_model

    m = models.BY_NAME.get(name)
    size = f" ({m.download_mb} MB)" if m else ""
    print(f"Downloading {name}{size}...")
    download_model(name)  # shows a progress bar
    print("Done.")


def print_models(cfg: Config, hw: hardware.Hardware, english_only: bool) -> list[models.Model]:
    rec = models.recommend(hw.gpu_vram_for_models, hw.ram_gb, hw.cpu_cores, english_only)
    current = rec if cfg.model == "auto" else cfg.model
    choices = models.available(english_only)
    header = f"{'#':>2}  {'model':<18} {'size':>7}  {'speed':<12} {'accuracy':<10} notes"
    print(f"  {DIM}{header}{RESET}")
    for i, m in enumerate(choices, 1):
        tags = []
        if m.name == rec:
            tags.append("recommended")
        if m.name == current:
            tags.append("current")
        if is_downloaded(m.name):
            tags.append("downloaded")
        vram = hw.gpu_vram_for_models
        if vram is not None and m.vram_gb > vram:
            tags.append("too big for free VRAM")
        tag = f"  {BOLD}<- {', '.join(tags)}{RESET}" if tags else ""
        print(f"  {i:>2}  {models.describe(m)}{tag}")
    return choices


def models_command(cfg: Config) -> int:
    hw = hardware.detect()
    english_only = all(h.language == "en" for h in cfg.hotkeys)
    print_models(cfg, hw, english_only)
    current = "auto (picks the recommended one)" if cfg.model == "auto" else cfg.model
    print(f"\nSwitch with: libreflow use <model>   {DIM}(current setting: {current}){RESET}")
    return 0


def use_command(cfg: Config, name: str) -> int:
    if name not in models.BY_NAME and name != "auto":
        print(f"Unknown model {name!r}. Options: auto, " + ", ".join(models.BY_NAME))
        return 2
    m = models.BY_NAME.get(name)
    if m and not m.multilingual and any(h.language != "en" for h in cfg.hotkeys):
        print(f"Note: {name} is English-only; your non-English hotkeys won't work well with it.")
    if name != "auto" and not is_downloaded(name):
        download(name)
    cfg.model = name
    path = config.save(cfg)
    print(f"Model set to {name} in {path}")
    restart_service()
    return 0


# -- microphone ---------------------------------------------------------------

# ALSA plugin "devices" that aren't microphones; listing them only confuses.
_ALSA_PLUGINS = {"sysdefault", "lavrate", "samplerate", "speexrate", "speex", "upmix",
                 "vdownmix", "dmix", "dsnoop", "jack", "oss", "pulse", "pipewire"}


def input_devices() -> list[tuple[int, str]]:
    import sounddevice as sd

    return [(i, d["name"]) for i, d in enumerate(sd.query_devices())
            if d["max_input_channels"] > 0 and d["name"] not in _ALSA_PLUGINS]


def mic_test(device, seconds: float = 4.0) -> float:
    """Show a live level meter; return the peak level seen (0..1)."""
    import numpy as np
    import sounddevice as sd

    peak = 0.0
    width = 40
    with sd.InputStream(samplerate=16000, channels=1, dtype="float32",
                        blocksize=1600, device=device) as stream:
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            chunk, _ = stream.read(1600)
            level = min(1.0, float(np.sqrt(np.mean(chunk**2))) * 15)
            peak = max(peak, level)
            bar = "#" * int(level * width)
            print(f"\r  [{bar:<{width}}]", end="", flush=True)
    print()
    return peak


# -- service ------------------------------------------------------------------

def restart_service() -> None:
    if not shutil.which("systemctl"):
        return
    state = subprocess.run(["systemctl", "--user", "is-enabled", "libreflow.service"],
                           capture_output=True, text=True).stdout.strip()
    if state == "enabled":
        subprocess.run(["systemctl", "--user", "restart", "libreflow.service"], check=False)
        print("Restarted the LibreFlow service.")


# -- wizard -----------------------------------------------------------------

def setup_command(cfg: Config) -> int:
    print(f"{BOLD}LibreFlow setup{RESET}  {DIM}(press Enter to accept the default){RESET}")

    heading("1. Your machine")
    hw = hardware.detect()
    if hw.gpu:
        state = "usable" if hw.cuda_usable else "found, but CUDA isn't usable (will run on CPU)"
        g = hw.gpu
        print(f"  GPU:  {g.name}, {g.vram_gb:.0f} GB ({g.free_gb:.0f} GB free), {state}")
    else:
        print("  GPU:  none (NVIDIA) - LibreFlow will run on the CPU")
    print(f"  CPU:  {hw.cpu_cores} threads    RAM: {hw.ram_gb:.0f} GB    Session: {hw.session}")
    if hw.session == "wayland":
        print("  Warning: Wayland isn't supported yet. Log in with an X11/Xorg session.")

    heading("2. Languages")
    print("  Each language gets its own push-to-talk key. Codes: "
          + ", ".join(f"{k} ({v})" for k, v in list(LANGUAGES.items())[:6]) + ", ...")
    first = cfg.hotkeys[0].language if cfg.hotkeys else "en"
    lang1 = ask("  Language for Caps Lock", first)
    hotkeys = [Hotkey("caps_lock", lang1, 0.35)]
    second = next((h.language for h in cfg.hotkeys if h.key == "left_alt"), "")
    if yes("  Add a second language on Left Alt?", default=bool(second)):
        hotkeys.append(Hotkey("left_alt", ask("  Language for Left Alt", second or "bn"), 0.5))
    cfg.hotkeys = hotkeys
    english_only = all(h.language == "en" for h in hotkeys)

    heading("3. Model")
    choices = print_models(cfg, hw, english_only)
    rec = models.recommend(hw.gpu_vram_for_models, hw.ram_gb, hw.cpu_cores, english_only)
    default_idx = next(i for i, m in enumerate(choices, 1) if m.name == rec)
    while True:
        pick = ask("  Choose a model number", str(default_idx))
        if pick.isdigit() and 1 <= int(pick) <= len(choices):
            cfg.model = choices[int(pick) - 1].name
            break
        print("  Please enter one of the numbers above.")
    cfg.device = "auto"
    cfg.compute_type = "auto"

    heading("4. Microphone")
    devices = input_devices()
    for i, name in devices:
        print(f"  {i:>3}  {name}")
    current = "" if cfg.microphone is None else str(cfg.microphone)
    mic = ask("  Device number or name (Enter = system default)", current)
    if not mic:
        cfg.microphone = None
    else:
        cfg.microphone = int(mic) if mic.isdigit() else mic
    if yes("  Test it now? Speak for 4 seconds"):
        try:
            peak = mic_test(cfg.microphone)
            if peak < 0.05:
                print("  Very quiet. Raise the input volume in Settings > Sound,"
                      " or pick another mic.")
            elif peak > 0.98:
                print("  Clipping. Lower the input volume a bit.")
            else:
                print("  Sounds good.")
        except Exception as e:
            print(f"  Couldn't open that device: {e}")

    heading("5. Saving")
    path = config.save(cfg)
    print(f"  Wrote {path}")
    if not is_downloaded(cfg.model):
        download(cfg.model)
    restart_service()

    print(f"\n{BOLD}All set.{RESET} Hold Caps Lock, speak, and let go.")
    print("Change the model later with `libreflow models` and `libreflow use <name>`.")
    return 0
