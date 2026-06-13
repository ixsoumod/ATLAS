"""
Tests de AudioBridge — connexion audio → core.
Aucun matériel requis : AudioEvent construit à la main.
"""

import time

import pytest

from atlas.bridge.audio_handler import AudioBridge, SimpleIntentParser
from atlas.config import AtlasConfig
from atlas.core import Atlas
from atlas.perception.audio.anomaly import AcousticEvent, AnomalyResult
from atlas.perception.audio.analysis import EmotionEstimate, TonalFeatures
from atlas.perception.audio.localization import SourceLocation
from atlas.perception.audio.pipeline import AudioEvent
from atlas.perception.audio.transcription import TranscriptionResult


@pytest.fixture
def atlas():
    return Atlas(AtlasConfig(operator_id="test"))


@pytest.fixture
def bridge(atlas):
    return AudioBridge(atlas=atlas)


# ---------------------------------------------------------------------------
# SimpleIntentParser
# ---------------------------------------------------------------------------

class TestIntentParser:

    def test_command_detected(self):
        p = SimpleIntentParser()
        r = p.parse("arrête le système")
        assert r.intent == "command"
        assert r.confidence > 0.5

    def test_query_detected(self):
        p = SimpleIntentParser()
        r = p.parse("quel est ton statut ?")
        assert r.intent == "query"

    def test_unknown_fallback(self):
        p = SimpleIntentParser()
        r = p.parse("blablabla xyz")
        assert r.intent == "unknown"


# ---------------------------------------------------------------------------
# Anomalie critique → alert_notification
# ---------------------------------------------------------------------------

class TestBridgeAnomaly:

    def _alarm_event(self):
        return AudioEvent(
            timestamp=time.time(),
            anomaly=AnomalyResult(
                event=AcousticEvent.ALARM,
                confidence=0.85,
                energy_dbfs=-20.0,
                details={},
            ),
        )

    def test_alarm_triggers_alert_action(self, atlas, bridge):
        bridge.handle(self._alarm_event())
        log = atlas.audit_log
        assert any(
            e.get("category") == "alert_notification" and e.get("allowed")
            for e in log
        )

    def test_impact_triggers_alert_action(self, atlas, bridge):
        event = AudioEvent(
            timestamp=time.time(),
            anomaly=AnomalyResult(
                event=AcousticEvent.IMPACT,
                confidence=0.70,
                energy_dbfs=-10.0,
                details={"energy_delta_db": 25.0},
            ),
        )
        bridge.handle(event)
        assert any(e.get("category") == "alert_notification" for e in atlas.audit_log)

    def test_background_does_not_trigger_alert(self, atlas, bridge):
        event = AudioEvent(
            timestamp=time.time(),
            anomaly=AnomalyResult(
                event=AcousticEvent.BACKGROUND,
                confidence=0.9,
                energy_dbfs=-35.0,
                details={},
            ),
        )
        bridge.handle(event)
        assert not any(e.get("category") == "alert_notification" for e in atlas.audit_log)

    def test_alert_cooldown_prevents_duplicates(self, atlas, bridge):
        e = self._alarm_event()
        bridge.handle(e)
        bridge.handle(e)  # deuxième appel immédiat → cooldown
        alerts = [x for x in atlas.audit_log if x.get("category") == "alert_notification"]
        assert len(alerts) == 1


# ---------------------------------------------------------------------------
# Parole → voice_command
# ---------------------------------------------------------------------------

class TestBridgeSpeech:

    def _speech_event(self, text="arrête le rapport", confidence=0.8):
        return AudioEvent(
            timestamp=time.time(),
            transcription=TranscriptionResult(
                text=text,
                language="fr",
                confidence=confidence,
                segments=[],
            ),
            tonal=TonalFeatures(
                pitch_hz=150.0,
                energy_dbfs=-25.0,
                is_voiced=True,
                speaking_rate=3.0,
                mfcc=None,
            ),
        )

    def test_speech_triggers_voice_command(self, atlas, bridge):
        bridge.handle(self._speech_event())
        assert any(e.get("category") == "voice_command" for e in atlas.audit_log)

    def test_low_confidence_speech_ignored(self, atlas, bridge):
        bridge.handle(self._speech_event(confidence=0.1))
        assert not any(e.get("category") == "voice_command" for e in atlas.audit_log)

    def test_empty_transcription_ignored(self, atlas, bridge):
        event = AudioEvent(
            timestamp=time.time(),
            transcription=TranscriptionResult(text="", language="fr", confidence=0.9),
        )
        bridge.handle(event)
        assert not any(e.get("category") == "voice_command" for e in atlas.audit_log)


# ---------------------------------------------------------------------------
# Émotion → context_update
# ---------------------------------------------------------------------------

class TestBridgeEmotion:

    def test_emotion_change_triggers_context_update(self, atlas, bridge):
        event = AudioEvent(
            timestamp=time.time(),
            emotion=EmotionEstimate(label="angry", arousal=0.8, valence=0.2),
        )
        bridge.handle(event)
        assert any(
            e.get("category") == "context_update"
            and e.get("action") == "operator_emotion_changed"
            for e in atlas.audit_log
        )

    def test_same_emotion_no_duplicate(self, atlas, bridge):
        event = AudioEvent(
            timestamp=time.time(),
            emotion=EmotionEstimate(label="neutral", arousal=0.0, valence=0.5),
        )
        bridge.handle(event)  # neutral → neutral : pas de changement
        assert not any(e.get("action") == "operator_emotion_changed" for e in atlas.audit_log)


# ---------------------------------------------------------------------------
# Localisation → context_update
# ---------------------------------------------------------------------------

class TestBridgeLocation:

    def test_high_confidence_location_logged(self, atlas, bridge):
        event = AudioEvent(
            timestamp=time.time(),
            location=SourceLocation(tdoa_s=0.0002, azimuth_deg=30.0, confidence=0.8),
        )
        bridge.handle(event)
        assert any(
            e.get("action") == "sound_source_localized" for e in atlas.audit_log
        )

    def test_low_confidence_location_ignored(self, atlas, bridge):
        event = AudioEvent(
            timestamp=time.time(),
            location=SourceLocation(tdoa_s=0.0, azimuth_deg=0.0, confidence=0.2),
        )
        bridge.handle(event)
        assert not any(e.get("action") == "sound_source_localized" for e in atlas.audit_log)


# ---------------------------------------------------------------------------
# on_action handler
# ---------------------------------------------------------------------------

class TestOnActionHandler:

    def test_handler_called_on_voice_command(self, atlas, bridge):
        received = []
        atlas.on_action("voice_command", lambda action, params: received.append(params["text"]))

        event = AudioEvent(
            timestamp=time.time(),
            transcription=TranscriptionResult(
                text="lance le rapport", language="fr", confidence=0.85
            ),
        )
        bridge.handle(event)
        assert received == ["lance le rapport"]

    def test_handler_called_on_alert(self, atlas, bridge):
        alerts = []
        atlas.on_action("alert_notification", lambda a, p: alerts.append(p["event_type"]))

        event = AudioEvent(
            timestamp=time.time(),
            anomaly=AnomalyResult(
                event=AcousticEvent.ALARM, confidence=0.9, energy_dbfs=-15.0, details={}
            ),
        )
        bridge.handle(event)
        assert alerts == ["alarm"]
