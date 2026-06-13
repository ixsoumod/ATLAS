"""
Module de perception audio.
Écoute et transcrit — ne prend aucune action physique.
Toute réaction à l'audio passe par core.request_action().
"""

import logging
from dataclasses import dataclass
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class AudioChunk:
    sample_rate: int
    channels: int
    data: bytes


class AudioModule:
    """Traite les entrées audio. Perception uniquement, pas d'actuation."""

    def __init__(self):
        self._active = False

    def start(self) -> None:
        self._active = True
        logger.info("[AUDIO] started")

    def stop(self) -> None:
        self._active = False
        logger.info("[AUDIO] stopped")

    def capture(self, duration_ms: int = 100) -> Optional[AudioChunk]:
        if not self._active:
            return None
        return None  # à implémenter avec le driver audio réel

    def transcribe(self, chunk: Optional[AudioChunk]) -> str:
        """Transcrit un segment audio en texte."""
        if chunk is None:
            return ""
        return ""  # à implémenter avec un modèle STT

    def localize_source(self, chunk: Optional[AudioChunk]) -> Optional[dict]:
        """Estime la direction et distance d'une source sonore."""
        if chunk is None:
            return None
        return None  # à implémenter avec traitement de signal
