"""The Whisper models LibreFlow offers, and which one suits this machine."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Model:
    name: str
    download_mb: int
    vram_gb: float          # approx. GPU memory in float16
    multilingual: bool
    speed: str              # rough, relative
    accuracy: str
    note: str = ""


# Ordered small -> large. VRAM figures are rough peaks while decoding.
CATALOG = [
    Model("tiny", 75, 0.6, True, "fastest", "low", "testing, very old machines"),
    Model("base", 145, 0.8, True, "very fast", "fair", "older CPUs"),
    Model("small", 480, 1.2, True, "fast", "good", "best CPU choice"),
    Model("medium", 1500, 2.8, True, "medium", "very good", ""),
    Model("distil-large-v3.5", 1500, 2.5, False, "very fast", "excellent",
          "English only"),
    Model("large-v3-turbo", 1600, 3.0, True, "very fast", "excellent",
          "near large-v3 quality, ~4x faster"),
    Model("large-v3", 3100, 4.5, True, "slowest", "best", "most accurate"),
]

BY_NAME = {m.name: m for m in CATALOG}


def recommend(
    gpu_vram_gb: float | None,
    ram_gb: float,
    cpu_cores: int,
    english_only: bool = False,
) -> str:
    """Pick a default model.

    On a GPU, accuracy is basically free, so take the best model that fits
    with some headroom. On CPU, latency is what you feel while dictating, so
    stay small.
    """
    if gpu_vram_gb is not None:
        if gpu_vram_gb >= 6:
            return "large-v3"
        if gpu_vram_gb >= 4:
            return "distil-large-v3.5" if english_only else "large-v3-turbo"
        if gpu_vram_gb >= 2:
            return "small"
        # tiny GPUs: fall through to the CPU logic
    if cpu_cores >= 8 and ram_gb >= 8:
        return "small"
    return "base"


def available(english_only: bool) -> list[Model]:
    return [m for m in CATALOG if m.multilingual or english_only]


def describe(m: Model) -> str:
    size = f"{m.download_mb / 1000:.1f} GB" if m.download_mb >= 1000 else f"{m.download_mb} MB"
    return f"{m.name:<18} {size:>7}  {m.speed:<12} {m.accuracy:<10} {m.note}"
