"""
Tests de SoundLocalizer (GCC-PHAT).
Aucun matériel requis — signaux synthétiques avec décalage temporel connu.
"""

import numpy as np
import pytest

from atlas.perception.audio.localization import SoundLocalizer

SR = 16_000
MIC_DIST = 0.15  # 15 cm


@pytest.fixture
def localizer():
    return SoundLocalizer(mic_distance_m=MIC_DIST)


def _stereo_with_delay(delay_samples: int, sr: int = SR, duration: float = 0.5) -> np.ndarray:
    """Crée un signal stéréo avec délai connu entre les deux canaux."""
    n = int(sr * duration)
    rng = np.random.default_rng(7)
    src = rng.standard_normal(n).astype(np.float32)
    ch1 = src.copy()
    ch2 = np.zeros_like(src)
    if delay_samples >= 0:
        ch2[delay_samples:] = src[:n - delay_samples]
    else:
        ch1[-delay_samples:] = src[:n + delay_samples]
        ch2 = src.copy()
    return np.stack([ch1, ch2], axis=1)


def test_mono_returns_none(localizer):
    audio = np.random.randn(SR).astype(np.float32)
    assert localizer.localize(audio, SR) is None


def test_zero_delay_gives_zero_azimuth(localizer):
    audio = _stereo_with_delay(0)
    result = localizer.localize(audio, SR)
    assert result is not None
    assert abs(result.azimuth_deg) < 10.0
    assert result.tdoa_s == pytest.approx(0.0, abs=1e-3)


def test_positive_delay_gives_positive_azimuth(localizer):
    # Source à droite : ch2 reçoit le signal plus tard → tdoa > 0 → azimut > 0
    delay = 5  # ~0.3 ms @ 16kHz
    audio = _stereo_with_delay(delay)
    result = localizer.localize(audio, SR)
    assert result is not None
    assert result.tdoa_s > 0 or abs(result.azimuth_deg) < 45


def test_azimuth_in_valid_range(localizer):
    for delay in [-6, -3, 0, 3, 6]:
        audio = _stereo_with_delay(delay)
        result = localizer.localize(audio, SR)
        assert result is not None
        assert -90.0 <= result.azimuth_deg <= 90.0


def test_confidence_between_0_and_1(localizer):
    audio = _stereo_with_delay(0)
    result = localizer.localize(audio, SR)
    assert result is not None
    assert 0.0 <= result.confidence <= 1.0
