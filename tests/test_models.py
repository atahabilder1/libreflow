import pytest

from libreflow.hardware import parse_nvidia_smi
from libreflow.models import BY_NAME, CATALOG, available, recommend


@pytest.mark.parametrize("vram, ram, cores, english_only, expected", [
    (40.0, 64, 24, False, "large-v3"),        # workstation GPU
    (7.5, 16, 12, False, "large-v3"),         # 8 GB card
    (5.0, 16, 12, False, "large-v3-turbo"),   # 6 GB card with something else loaded
    (5.0, 16, 12, True, "distil-large-v3.5"),
    (3.0, 16, 8, False, "small"),
    (1.0, 16, 8, False, "small"),             # tiny GPU -> CPU logic
    (None, 32, 16, False, "small"),           # CPU only, decent machine
    (None, 4, 4, False, "base"),              # old laptop
])
def test_recommend(vram, ram, cores, english_only, expected):
    assert recommend(vram, ram, cores, english_only) == expected


def test_recommendation_always_fits_free_vram():
    for vram in [2, 2.5, 3, 4, 5, 6, 8, 12, 24]:
        for english_only in (False, True):
            m = BY_NAME[recommend(vram, 16, 8, english_only)]
            assert m.vram_gb <= vram


def test_english_only_models_hidden_for_other_languages():
    names = {m.name for m in available(english_only=False)}
    assert "distil-large-v3.5" not in names
    assert "large-v3" in names
    assert len(available(english_only=True)) == len(CATALOG)


def test_parse_nvidia_smi_picks_gpu_with_most_free_memory():
    out = "NVIDIA GeForce RTX 3060, 12288, 2048\nNVIDIA RTX A6000, 46068, 40680\n"
    gpu = parse_nvidia_smi(out)
    assert gpu.name == "NVIDIA RTX A6000"
    assert round(gpu.vram_gb) == 45
    assert round(gpu.free_gb) == 40


def test_parse_nvidia_smi_handles_garbage():
    assert parse_nvidia_smi("") is None
    assert parse_nvidia_smi("NVIDIA-SMI has failed because it couldn't communicate") is None
