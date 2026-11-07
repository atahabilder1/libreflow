"""Detecting what this machine can run."""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass


@dataclass
class GPU:
    name: str
    vram_gb: float
    free_gb: float


@dataclass
class Hardware:
    gpu: GPU | None
    cuda_usable: bool
    ram_gb: float
    cpu_cores: int
    session: str

    @property
    def gpu_vram_for_models(self) -> float | None:
        """VRAM we can count on, or None if the GPU can't be used."""
        if self.gpu is None or not self.cuda_usable:
            return None
        return self.gpu.free_gb


def parse_nvidia_smi(output: str) -> GPU | None:
    """Parse `nvidia-smi --query-gpu=name,memory.total,memory.free
    --format=csv,noheader,nounits`. Picks the GPU with the most free memory."""
    best = None
    for line in output.strip().splitlines():
        parts = [p.strip() for p in line.rsplit(",", 2)]
        if len(parts) != 3:
            continue
        try:
            gpu = GPU(parts[0], float(parts[1]) / 1024, float(parts[2]) / 1024)
        except ValueError:
            continue
        if best is None or gpu.free_gb > best.free_gb:
            best = gpu
    return best


def _gpu() -> GPU | None:
    if not shutil.which("nvidia-smi"):
        return None
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.total,memory.free",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=10,
        ).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    return parse_nvidia_smi(out)


def _cuda_usable() -> bool:
    try:
        import ctranslate2

        return ctranslate2.get_cuda_device_count() > 0
    except Exception:
        return False


def _ram_gb() -> float:
    try:
        with open("/proc/meminfo") as f:
            for line in f:
                if line.startswith("MemTotal:"):
                    return int(line.split()[1]) / 1024 / 1024
    except OSError:
        pass
    return 0.0


def detect() -> Hardware:
    gpu = _gpu()
    return Hardware(
        gpu=gpu,
        cuda_usable=gpu is not None and _cuda_usable(),
        ram_gb=_ram_gb(),
        cpu_cores=os.cpu_count() or 1,
        session=os.environ.get("XDG_SESSION_TYPE", "unknown"),
    )
