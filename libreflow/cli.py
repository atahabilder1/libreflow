from __future__ import annotations

import argparse
import logging
from pathlib import Path

from libreflow import __version__, config


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="libreflow",
        description="Hold a key, speak, and LibreFlow types what you said.",
    )
    parser.add_argument("-c", "--config", type=Path,
                        help=f"config file (default: {config.CONFIG_PATH})")
    parser.add_argument("--list-mics", action="store_true",
                        help="list audio input devices and exit")
    parser.add_argument("--check-config", action="store_true",
                        help="validate the config file and exit")
    parser.add_argument("-v", "--verbose", action="store_true",
                        help="debug logging (per-segment confidence, timings)")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)-7s %(message)s",
        datefmt="%H:%M:%S",
    )
    # Third-party libraries are chatty (model download checks etc.)
    for name in ("faster_whisper", "httpx", "huggingface_hub"):
        logging.getLogger(name).setLevel(logging.WARNING)

    if args.list_mics:
        import sounddevice as sd

        for i, dev in enumerate(sd.query_devices()):
            if dev["max_input_channels"] > 0:
                print(f"{i:3}  {dev['name']}")
        return 0

    try:
        cfg = config.load(args.config)
    except config.ConfigError as e:
        logging.error("config: %s", e)
        return 2

    if args.check_config:
        print("config OK")
        for h in cfg.hotkeys:
            print(f"  hold {h.key} ({h.hold}s) -> {h.language}")
        return 0

    from libreflow.app import run

    return run(cfg)
