"""
Pipeline audio complet : capture → analyse → événements.

Flux :
  AudioCapture → buffer glissant (50% overlap) → traitement par fenêtre :
    • AnomalyDetector  (toujours)
    • TonalAnalyzer + EmotionEstimate  (toujours)
    • Transcriber  (seulement si is_voiced)
    • SoundLocalizer  (seulement si multi-canal)
  → AudioEvent émis à tous les callbacks enregistrés
"""

import logging
import threading
import time
from dataclasses import dataclass, field
from typing import Callable, Optional

import numpy as np

from atlas.perception.audio.capture import AudioCapture
from atlas.perception.audio.transcription import Transcriber, TranscriptionResult
from atlas.perception.audio.analysis import TonalAnalyzer, TonalFeatures, EmotionEstimate
from atlas.perception.audio.localization import SoundLocalizer, SourceLocation
from atlas.perception.audio.anomaly import AnomalyDetector, AnomalyResult

logger = logging.getLogger(__name__)


@dataclass
class AudioEvent:
    timestamp: float
    transcription: Optional[TranscriptionResult] = None
    tonal: Optional[TonalFeatures] = None
    emotion: Optional[EmotionEstimate] = None
    location: Optional[SourceLocation] = None
    anomaly: Optional[AnomalyResult] = None


EventCallback = Callable[[AudioEvent], None]


class AudioPipeline:
    """
    Orchestre tous les modules audio dans un thread de fond.
    Chaque fenêtre de signal produit un AudioEvent envoyé aux callbacks.

    Usage :
        pipeline = AudioPipeline()
        pipeline.on_event(lambda e: print(e.transcription, e.emotion))
        pipeline.start()
        ...  # pipeline tourne en arrière-plan
        pipeline.stop()
    """

    def __init__(
        self,
        sample_rate: int = 16_000,
        channels: int = 1,
        window_s: float = 1.0,
        whisper_model: str = "base",
        mic_distance_m: float = 0.15,
        device: Optional[int] = None,
    ):
        self._sr = sample_rate
        self._channels = channels
        self._window = int(sample_rate * window_s)
        self._capture = AudioCapture(sample_rate=sample_rate, channels=channels, device=device)
        self._transcriber = Transcriber(model_size=whisper_model)
        self._analyzer = TonalAnalyzer()
        self._localizer = SoundLocalizer(mic_distance_m=mic_distance_m)
        self._anomaly = AnomalyDetector(sample_rate=sample_rate)
        self._callbacks: list[EventCallback] = []
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._buf = np.zeros((0, channels), dtype=np.float32)

    # ------------------------------------------------------------------
    # API publique
    # ------------------------------------------------------------------

    def on_event(self, callback: EventCallback) -> None:
        """Enregistre un callback appelé pour chaque fenêtre traitée."""
        self._callbacks.append(callback)

    def start(self) -> None:
        self._stop.clear()
        self._capture.start()
        self._thread = threading.Thread(target=self._run, daemon=True, name="atlas-audio")
        self._thread.start()
        logger.info("[PIPELINE] démarré window=%.1fs sr=%d ch=%d",
                    self._window / self._sr, self._sr, self._channels)

    def stop(self) -> None:
        self._stop.set()
        self._capture.stop()
        if self._thread:
            self._thread.join(timeout=5.0)
        logger.info("[PIPELINE] arrêté")

    # ------------------------------------------------------------------
    # Thread de traitement
    # ------------------------------------------------------------------

    def _run(self) -> None:
        while not self._stop.is_set():
            chunk = self._capture.get(timeout=0.1)
            if chunk is None:
                continue
            # Assure que le buffer est (N, channels)
            data = chunk.data if chunk.data.ndim == 2 else chunk.data[:, np.newaxis]
            self._buf = np.concatenate([self._buf, data], axis=0)
            if len(self._buf) >= self._window:
                window = self._buf[:self._window]
                self._buf = self._buf[self._window // 2:]  # overlap 50%
                self._process(window, chunk.timestamp)

    def _process(self, window: np.ndarray, timestamp: float) -> None:
        mono = window.mean(axis=1) if window.ndim > 1 else window
        event = AudioEvent(timestamp=timestamp)

        for step, fn in [
            ("anomaly",      lambda: self._run_anomaly(mono, event)),
            ("tonal",        lambda: self._run_tonal(mono, event)),
            ("transcription",lambda: self._run_transcription(mono, event)),
            ("localization", lambda: self._run_localization(window, event)),
        ]:
            try:
                fn()
            except Exception as exc:
                logger.debug("[PIPELINE] %s error: %s", step, exc)

        for cb in self._callbacks:
            try:
                cb(event)
            except Exception as exc:
                logger.error("[PIPELINE] callback error: %s", exc)

    def _run_anomaly(self, mono: np.ndarray, event: AudioEvent) -> None:
        event.anomaly = self._anomaly.detect(mono)

    def _run_tonal(self, mono: np.ndarray, event: AudioEvent) -> None:
        event.tonal = self._analyzer.analyze(mono, self._sr)
        if event.tonal:
            event.emotion = self._analyzer.estimate_emotion(event.tonal)

    def _run_transcription(self, mono: np.ndarray, event: AudioEvent) -> None:
        if event.tonal and event.tonal.is_voiced:
            event.transcription = self._transcriber.transcribe(mono, self._sr)

    def _run_localization(self, window: np.ndarray, event: AudioEvent) -> None:
        event.location = self._localizer.localize(window, self._sr)
