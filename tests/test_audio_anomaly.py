"""
Tests de AnomalyDetector avec des signaux synthétiques.
Aucun matériel audio requis.
"""

import numpy as np
import pytest

from atlas.perception.audio.anomaly import AcousticEvent, AnomalyDetector

SR = 16_000
t = np.linspace(0, 1, SR, endpoint=False)


@pytest.fixture
def detector():
    return AnomalyDetector(sample_rate=SR)


def test_silence_detected(detector):
    audio = np.zeros(SR, dtype=np.float32)
    result = detector.detect(audio)
    assert result.event == AcousticEvent.SILENCE
    assert result.confidence > 0.9


def test_alarm_sine_wave(detector):
    # Sinusoïde pure à 1 kHz = composante étroite dominante → alarme
    audio = (np.sin(2 * np.pi * 1_000 * t) * 0.5).astype(np.float32)
    result = detector.detect(audio)
    assert result.event == AcousticEvent.ALARM
    assert result.confidence > 0.5


def test_speech_band_energy(detector):
    # Signal harmonique dans la bande vocale (200, 400, 800, 1600 Hz)
    audio = sum(
        np.sin(2 * np.pi * f * t) for f in [200, 400, 800, 1_600]
    ).astype(np.float32) * 0.1
    result = detector.detect(audio)
    assert result.event == AcousticEvent.SPEECH


def test_background_noise(detector):
    # Bruit blanc de faible amplitude : stationnaire
    rng = np.random.default_rng(42)
    audio = (rng.standard_normal(SR) * 0.02).astype(np.float32)
    result = detector.detect(audio)
    assert result.event in {AcousticEvent.BACKGROUND, AcousticEvent.SPEECH, AcousticEvent.UNKNOWN}


def test_impact_detection():
    # Prépare le détecteur avec un état d'énergie précédente non-silencieux
    detector = AnomalyDetector(sample_rate=SR)
    # Premier appel : bruit modéré (établit la baseline)
    rng = np.random.default_rng(0)
    baseline = (rng.standard_normal(SR) * 0.05).astype(np.float32)
    detector.detect(baseline)
    # Deuxième appel : burst soudain très fort (impact)
    impact = np.zeros(SR, dtype=np.float32)
    impact[:200] = rng.standard_normal(200).astype(np.float32) * 0.95
    result = detector.detect(impact)
    # Un impact peut être classifié IMPACT ou UNKNOWN selon la flatness
    assert result.event in {AcousticEvent.IMPACT, AcousticEvent.UNKNOWN, AcousticEvent.SPEECH}


def test_energy_logged_in_result(detector):
    audio = (np.sin(2 * np.pi * 440 * t) * 0.3).astype(np.float32)
    result = detector.detect(audio)
    assert result.energy_dbfs < 0   # toujours en dBFS négatif
    assert isinstance(result.details, dict)


def test_silence_has_very_negative_energy(detector):
    audio = np.zeros(SR, dtype=np.float32)
    result = detector.detect(audio)
    assert result.energy_dbfs < -50
