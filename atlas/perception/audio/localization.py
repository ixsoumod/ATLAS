"""
Localisation de source sonore par GCC-PHAT
(Generalized Cross-Correlation with Phase Transform).

Nécessite au moins 2 canaux audio.
Retourne le TDOA (différence de temps d'arrivée) et l'azimut estimé.

Aucune dépendance externe — numpy seulement.
"""

import logging
from dataclasses import dataclass
from typing import Optional

import numpy as np

logger = logging.getLogger(__name__)


@dataclass
class SourceLocation:
    tdoa_s: float        # différence de temps d'arrivée (secondes)
    azimuth_deg: float   # angle horizontal estimé (-90° → +90°)
    confidence: float    # pic de corrélation normalisé (0.0 → 1.0)


class SoundLocalizer:
    """
    Localisation par GCC-PHAT sur une paire de microphones.
    mic_distance_m : distance inter-microphones en mètres (défaut 15 cm).
    """

    SPEED_OF_SOUND_M_S = 343.0

    def __init__(self, mic_distance_m: float = 0.15):
        self.mic_distance_m = mic_distance_m
        self._max_tdoa = mic_distance_m / self.SPEED_OF_SOUND_M_S

    def localize(self, audio: np.ndarray, sample_rate: int) -> Optional[SourceLocation]:
        """
        audio : (samples, channels) avec channels >= 2.
        Retourne None si l'audio est mono.
        """
        if audio.ndim < 2 or audio.shape[1] < 2:
            logger.debug("[LOCALIZE] au moins 2 canaux requis (reçu %s)", audio.shape)
            return None

        ch1 = audio[:, 0].astype(np.float64)
        ch2 = audio[:, 1].astype(np.float64)
        tdoa, peak = self._gcc_phat(ch1, ch2, sample_rate)
        azimuth = self._tdoa_to_azimuth(tdoa)
        return SourceLocation(
            tdoa_s=float(tdoa),
            azimuth_deg=float(azimuth),
            confidence=float(np.clip(peak, 0.0, 1.0)),
        )

    def _gcc_phat(self, sig1: np.ndarray, sig2: np.ndarray, fs: int) -> tuple[float, float]:
        n = sig1.shape[0] + sig2.shape[0]
        S1 = np.fft.rfft(sig1, n=n)
        S2 = np.fft.rfft(sig2, n=n)
        R = S1 * np.conj(S2)
        R /= (np.abs(R) + 1e-10)    # normalisation de phase (PHAT)
        cc = np.fft.irfft(R, n=n)

        max_shift = min(int(fs * self._max_tdoa) + 1, n // 2)
        # réorganise pour avoir le décalage 0 au centre
        cc = np.concatenate((cc[-max_shift:], cc[:max_shift + 1]))
        peak_idx = int(np.argmax(np.abs(cc)))
        shift = peak_idx - max_shift
        tdoa = shift / fs
        peak_val = float(np.abs(cc[peak_idx]) / (np.max(np.abs(cc)) + 1e-10))
        return tdoa, peak_val

    def _tdoa_to_azimuth(self, tdoa: float) -> float:
        ratio = float(np.clip(tdoa / self._max_tdoa, -1.0, 1.0))
        return float(np.degrees(np.arcsin(ratio)))
