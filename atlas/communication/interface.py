"""
Interface de communication pour ATLAS.
Les messages sortants vers l'extérieur sont toujours soumis à approbation
humaine via le garde-fou `communication_send` avant transmission.
"""

import logging
from typing import Callable, Optional

logger = logging.getLogger(__name__)

MessageHandler = Callable[[str, dict], None]


class CommunicationInterface:
    """
    Gère les messages entrants et sortants.
    Les envois externes sont mis en file d'attente jusqu'à approbation humaine.
    """

    def __init__(self):
        self._handlers: dict[str, MessageHandler] = {}
        self._outbox: list[dict] = []

    def register_handler(self, channel: str, handler: MessageHandler) -> None:
        self._handlers[channel] = handler

    def receive(self, channel: str, message: dict) -> None:
        """Traite un message entrant."""
        handler = self._handlers.get(channel)
        if handler:
            logger.info("[COMM] received channel=%s", channel)
            handler(channel, message)

    def queue_outbound(self, channel: str, payload: dict) -> int:
        """
        Met un message en file d'attente.
        L'envoi effectif nécessite une approbation via send_approved().
        """
        index = len(self._outbox)
        self._outbox.append({"channel": channel, "payload": payload, "sent": False})
        logger.info("[COMM] outbound queued index=%d channel=%s", index, channel)
        return index

    def send_approved(self, queue_index: int) -> bool:
        """Envoie un message approuvé par un humain."""
        if queue_index >= len(self._outbox):
            return False
        entry = self._outbox[queue_index]
        if entry["sent"]:
            return False
        entry["sent"] = True
        logger.info("[COMM] sending channel=%s", entry["channel"])
        # À implémenter : transmission réelle via le canal approprié
        return True

    @property
    def pending_outbound(self) -> list[dict]:
        return [e for e in self._outbox if not e["sent"]]
