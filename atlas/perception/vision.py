"""
Module de perception visuelle.
Lecture seule — aucun contrôle d'actuateur ici.
Toute action physique déclenchée suite à une perception passe par core.request_action().
"""

import logging
from dataclasses import dataclass
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class Frame:
    width: int
    height: int
    channels: int
    data: bytes


class VisionModule:
    """Traite les entrées visuelles. Perception uniquement, pas d'actuation."""

    def __init__(self):
        self._active = False

    def start(self) -> None:
        self._active = True
        logger.info("[VISION] started")

    def stop(self) -> None:
        self._active = False
        logger.info("[VISION] stopped")

    def capture_frame(self) -> Optional[Frame]:
        """Capture une image. Retourne None si le module est inactif."""
        if not self._active:
            return None
        logger.debug("[VISION] frame captured")
        return None  # à implémenter avec le driver caméra réel

    def detect_objects(self, frame: Optional[Frame]) -> list[dict]:
        """Retourne les objets détectés : [{class, confidence, bbox}]."""
        if frame is None:
            return []
        return []  # à implémenter avec un modèle de détection
