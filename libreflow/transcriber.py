"""Speech-to-text with faster-whisper."""

from __future__ import annotations

import logging
import time
from collections.abc import Iterator

import numpy as np

from libreflow.config import Config

log = logging.getLogger(__name__)

# A short instruction in the target language nudges Whisper toward proper
# punctuation and capitalisation.
PROMPTS = {
    "en": "Use proper grammar, punctuation, and capitalization.",
    "bn": "সঠিক বানান ও যতিচিহ্ন ব্যবহার করুন।",
}


def normalize(audio: np.ndarray, max_gain: float) -> np.ndarray:
    """Peak-normalise quiet recordings to ~0.9, without boosting more than max_gain."""
    peak = float(np.max(np.abs(audio))) if audio.size else 0.0
    if peak < 1e-4:
        return audio
    return audio * min(0.9 / peak, max_gain)


def build_prompt(language: str | None, vocabulary: list[str]) -> str | None:
    parts = []
    if language in PROMPTS:
        parts.append(PROMPTS[language])
    if vocabulary:
        parts.append("Vocabulary: " + ", ".join(vocabulary) + ".")
    return " ".join(parts) or None


def is_hallucination(no_speech_prob: float, avg_logprob: float) -> bool:
    """Whisper invents text for silence ("Thank you.", "Subscribe!"). Those
    segments come with a high no-speech probability and low confidence."""
    return no_speech_prob > 0.6 and avg_logprob < -0.8


def _cuda_available() -> bool:
    try:
        import ctranslate2

        return ctranslate2.get_cuda_device_count() > 0
    except Exception:
        return False


def resolve(model: str, device: str, compute_type: str) -> tuple[str, str, str]:
    if device == "auto":
        device = "cuda" if _cuda_available() else "cpu"
    if compute_type == "auto":
        compute_type = "float16" if device == "cuda" else "int8"
    if model == "auto":
        # large-v3 needs ~4 GB of VRAM; on CPU it's too slow for dictation.
        model = "large-v3" if device == "cuda" else "small"
    return model, device, compute_type


class Transcriber:
    def __init__(self, cfg: Config):
        from faster_whisper import WhisperModel

        self.cfg = cfg
        model, device, compute_type = resolve(cfg.model, cfg.device, cfg.compute_type)
        log.info("Loading Whisper %s on %s (%s)...", model, device, compute_type)
        try:
            self.model = WhisperModel(model, device=device, compute_type=compute_type)
        except Exception as e:
            if device != "cuda":
                raise
            model, device, compute_type = resolve(cfg.model, "cpu", "auto")
            log.warning("GPU load failed (%s). Falling back to %s on CPU.", e, model)
            self.model = WhisperModel(model, device=device, compute_type=compute_type)
        self.device = device
        log.info("Model ready.")

    def transcribe(self, audio: np.ndarray, language: str) -> Iterator[str]:
        """Yield text segment by segment, so typing can start before the
        whole recording has been decoded."""
        lang = None if language == "auto" else language
        audio = normalize(audio, self.cfg.max_gain)
        started = time.monotonic()

        segments, _info = self.model.transcribe(
            audio,
            language=lang,
            beam_size=self.cfg.beam_size,
            vad_filter=True,
            vad_parameters=dict(min_silence_duration_ms=500),
            initial_prompt=build_prompt(lang, self.cfg.vocabulary),
            # Carry context across Whisper's 30 s windows for long dictation.
            condition_on_previous_text=True,
        )

        for seg in segments:
            text = seg.text.strip()
            if not text:
                continue
            skipped = is_hallucination(seg.no_speech_prob, seg.avg_logprob)
            log.debug(
                "segment %.1f-%.1fs logprob=%.2f no_speech=%.2f%s",
                seg.start, seg.end, seg.avg_logprob, seg.no_speech_prob,
                " (skipped)" if skipped else "",
            )
            if self.cfg.log_transcripts:
                log.info("text: %s", text)
            if not skipped:
                yield text

        log.debug("decoded %.1fs of audio in %.2fs",
                  len(audio) / 16000, time.monotonic() - started)
