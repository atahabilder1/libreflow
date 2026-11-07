from __future__ import annotations

import argparse
import logging
from pathlib import Path

from libreflow import __version__, config


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="libreflow",
        description="Hold a key, speak, and LibreFlow types what you said.",
        epilog="Run without a command to start dictation.",
    )
    parser.add_argument("-c", "--config", type=Path,
                        help=f"config file (default: {config.CONFIG_PATH})")
    parser.add_argument("-v", "--verbose", action="store_true",
                        help="debug logging (per-segment confidence, timings)")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")

    sub = parser.add_subparsers(dest="command", metavar="command")
    sub.add_parser("setup", help="guided setup: hardware check, model, languages, mic")
    sub.add_parser("models", help="list models, with the one recommended for this machine")
    use = sub.add_parser("use", help="switch to another model (downloads it if needed)")
    use.add_argument("model")
    sub.add_parser("mics", help="list audio input devices")
    sub.add_parser("check", help="validate the config file")
    # old flag spellings
    parser.add_argument("--list-mics", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--check-config", action="store_true", help=argparse.SUPPRESS)

    args = parser.parse_args(argv)
    if args.list_mics:
        args.command = "mics"
    if args.check_config:
        args.command = "check"

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)-7s %(message)s",
        datefmt="%H:%M:%S",
    )
    # Third-party libraries are chatty (model download checks etc.)
    for name in ("faster_whisper", "httpx", "huggingface_hub"):
        logging.getLogger(name).setLevel(logging.WARNING)

    if args.command == "mics":
        from libreflow.setup import input_devices

        for i, name in input_devices():
            print(f"{i:3}  {name}")
        return 0

    if args.config:
        config.CONFIG_PATH = args.config  # so setup/use save back to the same file

    try:
        cfg = config.load(args.config)
    except config.ConfigError as e:
        logging.error("config: %s", e)
        if args.command == "setup":
            logging.error("starting from defaults; your old file is kept as config.toml.bak")
            cfg = config.Config()
        else:
            return 2

    if args.command == "check":
        print("config OK")
        print(f"  model: {cfg.model}")
        for h in cfg.hotkeys:
            print(f"  hold {h.key} ({h.hold}s) -> {h.language}")
        return 0

    if args.command in ("setup", "models", "use"):
        from libreflow import setup

        try:
            if args.command == "setup":
                return setup.setup_command(cfg)
            if args.command == "models":
                return setup.models_command(cfg)
            return setup.use_command(cfg, args.model)
        except KeyboardInterrupt:
            print("\nCancelled.")
            return 130

    from libreflow.app import run

    return run(cfg)
