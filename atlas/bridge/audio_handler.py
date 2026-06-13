"""
Pont entre le pipeline audio et le cœur d'ATLAS.

Flux :
  AudioEvent (pipeline) → AudioBridge.handle() → atlas.request_action() → Guardrails

Toutes les actions passent par les garde-fous — le bridge n'a aucun accès direct.

Catégories utilisées (toutes SAFE, aucune approbation humaine requise) :
  alert_notification  — anomalie acoustique critique (ALARM, IMPACT)
  voice_command       — parole détectée avec intention
  context_update      — changement d'émotion ou de localisation
"""

import logging
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING

from atlas.perception.audio.anomaly import AcousticEvent

if TYPE_CHECKING:
    from atlas.core import Atlas
    from atlas.perception.audio.pipeline import AudioEvent, AudioPipeline

logger = logging.getLogger(__name__)


@dataclass
class ParsedIntent:
    intent: str       # "command" | "query" | "unknown"
    text: str
    confidence: float


class SimpleIntentParser:
    """
    Parser de commandes vocales par mots-clés.
    À remplacer par un modèle NLU ou un LLM pour la production.
    """

    _COMMANDS = frozenset({
        "arrête", "stop", "halt", "pause",
        "démarre", "start", "lance", "exécute",
        "rapport", "report", "log",
        "statut", "status", "état",
        "alerte", "alert", "urgence",
        "confirme", "annule", "cancel",
    })

    _QUERIES = frozenset({
        "qu'est-ce", "quel", "quelle", "comment", "pourquoi", "où", "quand",
        "what", "how", "why", "when", "where", "who",
    })

    def parse(self, text: str) -> ParsedIntent:
        lower = text.lower()
        words = set(lower.split())
        if words & self._COMMANDS:
            return ParsedIntent(intent="command", text=text, confidence=0.75)
        if words & self._QUERIES:
            return ParsedIntent(intent="query", text=text, confidence=0.65)
        return ParsedIntent(intent="unknown", text=text, confidence=0.3)


class AudioBridge:
    """
    Connecte un AudioPipeline à une instance Atlas.

    Pour chaque AudioEvent :
      1. Anomalie critique (ALARM, IMPACT) → alert_notification
      2. Parole avec confiance suffisante → voice_command
      3. Changement d'émotion → context_update
      4. Source localisée (confiance > seuil) → context_update

    Un cooldown évite les alertes dupliquées dans une fenêtre de temps.
    """

    TRANSCRIPTION_MIN_CONFIDENCE = 0.3
    LOCATION_MIN_CONFIDENCE = 0.5
    ALERT_COOLDOWN_S = 5.0
    CRITICAL_EVENTS = frozenset({AcousticEvent.ALARM, AcousticEvent.IMPACT})

    def __init__(self, atlas: "Atlas"):
        self._atlas = atlas
        self._parser = SimpleIntentParser()
        self._last_emotion: str = "neutral"
        self._alert_ts: dict[str, float] = {}

    def attach(self, pipeline: "AudioPipeline") -> None:
        """Enregistre ce bridge comme callback du pipeline audio."""
        pipeline.on_event(self.handle)
        logger.info("[BRIDGE] attaché au pipeline audio")

    def handle(self, event: "AudioEvent") -> None:
        """Point d'entrée unique — appelé par le pipeline pour chaque fenêtre."""
        if event.anomaly:
            self._handle_anomaly(event)
        if event.transcription and event.transcription.text:
            self._handle_speech(event)
        if event.emotion and event.emotion.label != self._last_emotion:
            self._handle_emotion_change(event)
        if event.location:
            self._handle_location(event)

    # ------------------------------------------------------------------
    # Handlers
    # ------------------------------------------------------------------

    def _handle_anomaly(self, event: "AudioEvent") -> None:
        anomaly = event.anomaly
        if anomaly.event not in self.CRITICAL_EVENTS:
            return

        key = anomaly.event.value
        now = time.time()
        if now - self._alert_ts.get(key, 0.0) < self.ALERT_COOLDOWN_S:
            return  # cooldown actif : pas de doublon
        self._alert_ts[key] = now

        self._atlas.request_action(
            category="alert_notification",
            action="acoustic_event_detected",
            parameters={
                "event_type": anomaly.event.value,
                "confidence": round(anomaly.confidence, 3),
                "energy_dbfs": round(anomaly.energy_dbfs, 1),
                "details": anomaly.details,
                "timestamp": event.timestamp,
            },
        )
        logger.warning(
            "[BRIDGE] événement critique détecté : %s (conf=%.2f)",
            anomaly.event.value, anomaly.confidence,
        )

    def _handle_speech(self, event: "AudioEvent") -> None:
        tr = event.transcription
        if tr.confidence < self.TRANSCRIPTION_MIN_CONFIDENCE:
            return

        intent = self._parser.parse(tr.text)
        self._atlas.request_action(
            category="voice_command",
            action="utterance_received",
            parameters={
                "text": tr.text,
                "language": tr.language,
                "transcription_confidence": round(tr.confidence, 3),
                "intent": intent.intent,
                "intent_confidence": round(intent.confidence, 3),
                "emotion_context": self._last_emotion,
                "timestamp": event.timestamp,
            },
        )
        logger.info("[BRIDGE] commande vocale : '%s' (intent=%s)", tr.text, intent.intent)

    def _handle_emotion_change(self, event: "AudioEvent") -> None:
        emotion = event.emotion
        prev = self._last_emotion
        self._last_emotion = emotion.label
        self._atlas.request_action(
            category="context_update",
            action="operator_emotion_changed",
            parameters={
                "emotion_prev": prev,
                "emotion_new": emotion.label,
                "arousal": round(emotion.arousal, 3),
                "valence": round(emotion.valence, 3),
                "timestamp": event.timestamp,
            },
        )
        logger.debug("[BRIDGE] émotion : %s → %s", prev, emotion.label)

    def _handle_location(self, event: "AudioEvent") -> None:
        loc = event.location
        if loc.confidence < self.LOCATION_MIN_CONFIDENCE:
            return
        self._atlas.request_action(
            category="context_update",
            action="sound_source_localized",
            parameters={
                "azimuth_deg": round(loc.azimuth_deg, 1),
                "tdoa_s": round(loc.tdoa_s, 6),
                "confidence": round(loc.confidence, 3),
                "timestamp": event.timestamp,
            },
        )
