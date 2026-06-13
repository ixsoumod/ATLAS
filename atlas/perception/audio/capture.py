"""
Capture audio en temps réel via sounddevice.
Flux de AudioChunk dans une queue thread-safe ; le plus ancien chunk
est écrasé si la queue est pleine (jamais bloquant).
"""

import logging
import queue
import threading
import time
from dataclasses import dataclass
from typing import Optional

import numpy as np

logger = logging.getLogger(__name__)

try:
    import sounddevice as sd
    _SD_AVAILABLE = True
except ImportError:
    _SD_AVAILABLE = False
    logger.warning("[CAPTURE] sounddevice non installé — capture indisponible")


@dataclass
class AudioChunk:
    data: np.ndarray   # (samples, channels) float32
    sample_rate: int
    channels: int
    timestamp: float


class AudioCapture:
    """
    Capture continue depuis le(s) microphone(s).
    Pousse des AudioChunk dans une queue de sortie.
    """

    def __init__(
        self,
        sample_rate: int = 16_000,
        channels: int = 1,
        chunk_ms: int = 100,
        device: Optional[int] = None,
        queue_maxsize: int = 100,
    ):
        self.sample_rate = sample_rate
        self.channels = channels
        self.chunk_size = int(sample_rate * chunk_ms / 1000)
        self.device = device
        self._q: queue.Queue[AudioChunk] = queue.Queue(maxsize=queue_maxsize)
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        if not _SD_AVAILABLE:
            raise RuntimeError("sounddevice est requis pour la capture audio")
        self._stop.clear()
        self._thread = threading.Thread(target=self._stream, daemon=True)
        self._thread.start()
        logger.info("[CAPTURE] démarré sr=%d ch=%d chunk=%dms",
                    self.sample_rate, self.channels, self.chunk_size * 1000 // self.sample_rate)

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2.0)
        logger.info("[CAPTURE] arrêté")

    def get(self, timeout: float = 0.5) -> Optional[AudioChunk]:
        try:
            return self._q.get(timeout=timeout)
        except queue.Empty:
            return None

    def _stream(self) -> None:
        def _cb(indata, frames, time_info, status):
            if status:
                logger.warning("[CAPTURE] %s", status)
            chunk = AudioChunk(
                data=indata.copy(),
                sample_rate=self.sample_rate,
                channels=self.channels,
                timestamp=time.time(),
            )
            if self._q.full():
                try:
                    self._q.get_nowait()
                except queue.Empty:
                    pass
            self._q.put_nowait(chunk)

        with sd.InputStream(
            samplerate=self.sample_rate,
            channels=self.channels,
            dtype="float32",
            blocksize=self.chunk_size,
            device=self.device,
            callback=_cb,
        ):
            self._stop.wait()
