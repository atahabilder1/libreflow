import numpy as np

from libreflow import transcriber
from libreflow.transcriber import build_prompt, is_hallucination, normalize, resolve


def test_normalize_boosts_quiet_audio_to_target_peak():
    audio = np.array([0.1, -0.05], dtype=np.float32)
    out = normalize(audio, max_gain=20)
    assert np.isclose(np.max(np.abs(out)), 0.9)


def test_normalize_caps_gain():
    audio = np.array([0.001], dtype=np.float32)
    assert np.isclose(normalize(audio, max_gain=20)[0], 0.02)


def test_normalize_leaves_silence_and_empty_alone():
    silence = np.zeros(10, dtype=np.float32)
    assert np.array_equal(normalize(silence, 20), silence)
    assert normalize(np.zeros(0, dtype=np.float32), 20).size == 0


def test_prompt_includes_vocabulary():
    prompt = build_prompt("en", ["LibreFlow", "Wayne State"])
    assert prompt.startswith("Use proper grammar")
    assert prompt.endswith("Vocabulary: LibreFlow, Wayne State.")


def test_prompt_for_unknown_language_without_vocabulary():
    assert build_prompt("de", []) is None
    assert build_prompt(None, ["Kubernetes"]) == "Vocabulary: Kubernetes."


def test_hallucination_filter():
    assert is_hallucination(no_speech_prob=0.9, avg_logprob=-1.2)
    assert not is_hallucination(no_speech_prob=0.9, avg_logprob=-0.2)  # confident
    assert not is_hallucination(no_speech_prob=0.1, avg_logprob=-1.2)  # real speech


def test_resolve_auto(monkeypatch):
    monkeypatch.setattr(transcriber, "_cuda_available", lambda: True)
    assert resolve("auto", "auto", "auto") == ("large-v3", "cuda", "float16")
    monkeypatch.setattr(transcriber, "_cuda_available", lambda: False)
    assert resolve("auto", "auto", "auto") == ("small", "cpu", "int8")


def test_resolve_respects_explicit_choices():
    assert resolve("medium", "cpu", "float32") == ("medium", "cpu", "float32")
