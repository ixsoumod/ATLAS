"""
Speech-to-text via OpenAI Whisper.
Le modèle est chargé de façon paresseuse au premier appel.
Retourne le texte, la langue détectée, la confiance et les segments horodatés.
"""

import logging
from dataclasses import dataclass, field
from typing import Optional

import numpy as np

logger = logging.getLogger(__name__)

try:
    import whisper
    _WHISPER_AVAILABLE = True
except ImportError:
    _WHISPER_AVAILABLE = False
    logger.warning("[STT] openai-whisper non installé — transcription indisponible")


@dataclass
class TranscriptionResult:
    text: str
    language: str
    confidence: float           # 0.0 → 1.0 (moyenne exp(avg_logprob))
    segments: list[dict] = field(default_factory=list)


class Transcriber:
    """Transcription STT avec Whisper. Thread-safe (le modèle est read-only après chargement)."""

    def __init__(self, model_size: str = "base"):
        self._size = model_size
        self._model = None

    def transcribe(self, audio: np.ndarray, sample_rate: int = 16_000) -> TranscriptionResult:
        """
        audio : float32 numpy array mono ou multi-canal.
        Whisper attend du mono float32 à 16 kHz — rééchantillonnage automatique si besoin.
        """
        self._ensure_loaded()
        audio = self._to_mono_16k(audio, sample_rate)
        result = self._model.transcribe(audio, fp16=False)
        return TranscriptionResult(
            text=result["text"].strip(),
            language=result.get("language", "unknown"),
            confidence=self._mean_confidence(result.get("segments", [])),
            segments=result.get("segments", []),
        )

    def _ensure_loaded(self) -> None:
        if not _WHISPER_AVAILABLE:
            raise RuntimeError("openai-whisper est requis pour la transcription")
        if self._model is None:
            logger.info("[STT] chargement du modèle whisper=%s", self._size)
            self._model = whisper.load_model(self._size)

    def _to_mono_16k(self, audio: np.ndarray, sr: int) -> np.ndarray:
        if audio.ndim > 1:
            audio = audio.mean(axis=1)
        if sr != 16_000:
            try:
                import librosa
                audio = librosa.resample(audio, orig_sr=sr, target_sr=16_000)
            except ImportError:
                ratio = 16_000 / sr
                audio = np.interp(
                    np.linspace(0, len(audio), int(len(audio) * ratio)),
                    np.arange(len(audio)),
                    audio,
                )
        return audio.astype(np.float32)

    def _mean_confidence(self, segments: list[dict]) -> float:
        if not segments:
            return 0.0
        logprobs = [s.get("avg_logprob", -2.0) for s in segments]
        return float(np.clip(np.exp(np.mean(logprobs)), 0.0, 1.0))
