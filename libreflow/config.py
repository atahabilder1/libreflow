"""Loading and validating ~/.config/libreflow/config.toml."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10
    import tomli as tomllib

CONFIG_PATH = (
    Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "libreflow" / "config.toml"
)

# X11 keycodes. They refer to physical keys, so they don't change with the keyboard layout.
KEYCODES = {
    "caps_lock": 66,
    "left_alt": 64,
    "right_alt": 108,
    "left_ctrl": 37,
    "right_ctrl": 105,
    "right_super": 134,
    "menu": 135,
    "scroll_lock": 78,
    "pause": 127,
}


class ConfigError(Exception):
    pass


@dataclass
class Hotkey:
    key: str
    language: str = "en"
    hold: float = 0.35

    @property
    def keycode(self) -> int:
        if self.key in KEYCODES:
            return KEYCODES[self.key]
        if str(self.key).isdigit():
            return int(self.key)
        names = ", ".join(sorted(KEYCODES))
        raise ConfigError(f"unknown hotkey {self.key!r} (use one of: {names}, or a raw keycode)")


def _default_hotkeys() -> list[Hotkey]:
    return [Hotkey(key="caps_lock", language="en", hold=0.35)]


@dataclass
class Config:
    # [model]
    model: str = "auto"
    device: str = "auto"
    compute_type: str = "auto"
    beam_size: int = 5
    # [audio]
    microphone: str | int | None = None
    release_tail: float = 1.0
    quiet_chunks: int = 2
    max_gain: float = 20.0
    # [typing]
    typing_delay_ms: int = 20
    auto_space: bool = True
    # [overlay]
    overlay: bool = True
    # [vocabulary]
    vocabulary: list[str] = field(default_factory=list)
    # [logging]
    log_transcripts: bool = False
    # [[hotkey]]
    hotkeys: list[Hotkey] = field(default_factory=_default_hotkeys)


# TOML section -> {option name: Config attribute}
_SECTIONS = {
    "model": {
        "name": "model",
        "device": "device",
        "compute_type": "compute_type",
        "beam_size": "beam_size",
    },
    "audio": {
        "microphone": "microphone",
        "release_tail": "release_tail",
        "quiet_chunks": "quiet_chunks",
        "max_gain": "max_gain",
    },
    "typing": {"delay_ms": "typing_delay_ms", "auto_space": "auto_space"},
    "overlay": {"enabled": "overlay"},
    "vocabulary": {"words": "vocabulary"},
    "logging": {"transcripts": "log_transcripts"},
}


def from_dict(data: dict) -> Config:
    cfg = Config()

    unknown = set(data) - set(_SECTIONS) - {"hotkey"}
    if unknown:
        raise ConfigError(f"unknown section(s): {', '.join(sorted(unknown))}")

    for section, options in _SECTIONS.items():
        for key, value in data.get(section, {}).items():
            if key not in options:
                raise ConfigError(f"unknown option {key!r} in [{section}]")
            setattr(cfg, options[key], value)

    if "hotkey" in data:
        try:
            cfg.hotkeys = [Hotkey(**entry) for entry in data["hotkey"]]
        except TypeError as e:
            raise ConfigError(f"bad [[hotkey]] entry: {e}") from None
        if not cfg.hotkeys:
            raise ConfigError("at least one [[hotkey]] is required")

    codes = [h.keycode for h in cfg.hotkeys]  # also validates key names
    if len(codes) != len(set(codes)):
        raise ConfigError("the same key is bound to more than one [[hotkey]]")
    if cfg.device not in ("auto", "cuda", "cpu"):
        raise ConfigError("[model] device must be auto, cuda or cpu")
    if cfg.microphone == "":
        cfg.microphone = None
    return cfg


def _toml_value(value) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return repr(value)
    if isinstance(value, list):
        return "[" + ", ".join(_toml_value(v) for v in value) + "]"
    if value is None:
        return '""'
    escaped = str(value).replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def to_toml(cfg: Config) -> str:
    lines = [
        "# LibreFlow configuration. All options are documented in",
        "# https://github.com/atahabilder1/libreflow/blob/main/config.example.toml",
        "",
    ]
    for section, options in _SECTIONS.items():
        lines.append(f"[{section}]")
        for key, attr in options.items():
            lines.append(f"{key} = {_toml_value(getattr(cfg, attr))}")
        lines.append("")
    for h in cfg.hotkeys:
        lines += [
            "[[hotkey]]",
            f"key = {_toml_value(h.key)}",
            f"language = {_toml_value(h.language)}",
            f"hold = {_toml_value(h.hold)}",
            "",
        ]
    return "\n".join(lines)


def save(cfg: Config, path: Path | None = None) -> Path:
    path = Path(path) if path else CONFIG_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.with_suffix(".toml.bak").write_bytes(path.read_bytes())
    path.write_text(to_toml(cfg))
    return path


def load(path: Path | None = None) -> Config:
    path = Path(path) if path else CONFIG_PATH
    if not path.exists():
        return Config()
    try:
        with open(path, "rb") as f:
            data = tomllib.load(f)
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"{path}: {e}") from None
    try:
        return from_dict(data)
    except ConfigError as e:
        raise ConfigError(f"{path}: {e}") from None
