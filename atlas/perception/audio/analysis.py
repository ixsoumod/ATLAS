"""
Analyse tonale et émotionnelle du signal audio.

Extrait :
  - Pitch (fréquence fondamentale, Hz)
  - Énergie (dBFS)
  - Détection d'activité vocale (VAD)
  - Taux d'élocution (syllabes/s estimé par onsets)
  - MFCCs (13 coefficients)
  - Estimation d'émotion : arousal + valence → label

Dépendance : librosa
"""

import logging
from dataclasses import dataclass
from typing import Optional

import numpy as np

logger = logging.getLogger(__name__)

try:
    import librosa
    _LIBROSA_AVAILABLE = True
except ImportError:
    _LIBROSA_AVAILABLE = False
    logger.warning("[ANALYSIS] librosa non installé — analyse tonale indisponible")


@dataclass
class TonalFeatures:
    pitch_hz: float              # 0.0 = non-voisé
    energy_dbfs: float
    is_voiced: bool              # VAD
    speaking_rate: float         # onsets/s (proxy taux d'élocution)
    mfcc: Optional[np.ndarray]  # 13 MFCCs moyennés


@dataclass
class EmotionEstimate:
    label: str        # neutral | calm | excited | angry | sad | fearful
    arousal: float    # 0.0 (calme) → 1.0 (agité)
    valence: float    # 0.0 (négatif) → 1.0 (positif)


class TonalAnalyzer:

    VAD_THRESHOLD_DBFS = -40.0
    PITCH_MIN_HZ = 80.0
    PITCH_MAX_HZ = 400.0

    def analyze(self, audio: np.ndarray, sample_rate: int) -> TonalFeatures:
        if not _LIBROSA_AVAILABLE:
            raise RuntimeError("librosa est requis pour l'analyse tonale")
        audio = self._mono(audio)
        energy = self._energy_dbfs(audio)
        is_voiced = energy > self.VAD_THRESHOLD_DBFS
        pitch = self._pitch(audio, sample_rate) if is_voiced else 0.0
        rate = self._speaking_rate(audio, sample_rate) if is_voiced else 0.0
        mfcc = self._mfcc(audio, sample_rate)
        return TonalFeatures(
            pitch_hz=pitch,
            energy_dbfs=energy,
            is_voiced=is_voiced,
            speaking_rate=rate,
            mfcc=mfcc,
        )

    def estimate_emotion(self, features: TonalFeatures) -> EmotionEstimate:
        """
        Heuristique acoustique pour l'estimation d'émotion.
        Précision limitée sans modèle entraîné — utile comme baseline.
        """
        if not features.is_voiced:
            return EmotionEstimate(label="neutral", arousal=0.0, valence=0.5)

        pitch_norm = float(np.clip((features.pitch_hz - 80) / 320, 0, 1))
        energy_norm = float(np.clip((features.energy_dbfs + 60) / 60, 0, 1))
        rate_norm = float(np.clip(features.speaking_rate / 5.0, 0, 1))

        arousal = 0.4 * pitch_norm + 0.4 * energy_norm + 0.2 * rate_norm
        valence = 0.5

        if arousal > 0.7 and features.pitch_hz > 200:
            label, valence = "angry", 0.2
        elif arousal > 0.7:
            label, valence = "excited", 0.8
        elif arousal < 0.3 and features.energy_dbfs < -40:
            label, valence = "sad", 0.2
        elif arousal < 0.3:
            label, valence = "calm", 0.6
        elif features.pitch_hz > 300 and arousal > 0.5:
            label, valence = "fearful", 0.2
        else:
            label = "neutral"

        return EmotionEstimate(label=label, arousal=float(arousal), valence=float(valence))

    def _mono(self, audio: np.ndarray) -> np.ndarray:
        return audio.mean(axis=1) if audio.ndim > 1 else audio

    def _energy_dbfs(self, audio: np.ndarray) -> float:
        rms = float(np.sqrt(np.mean(audio ** 2)))
        return float(20 * np.log10(rms + 1e-10))

    def _pitch(self, audio: np.ndarray, sr: int) -> float:
        f0, _, _ = librosa.pyin(audio, fmin=self.PITCH_MIN_HZ, fmax=self.PITCH_MAX_HZ, sr=sr)
        valid = f0[~np.isnan(f0)]
        return float(np.median(valid)) if len(valid) > 0 else 0.0

    def _speaking_rate(self, audio: np.ndarray, sr: int) -> float:
        env = librosa.onset.onset_strength(y=audio, sr=sr)
        onsets = librosa.onset.onset_detect(onset_envelope=env, sr=sr)
        duration = len(audio) / sr
        return len(onsets) / duration if duration > 0 else 0.0

    def _mfcc(self, audio: np.ndarray, sr: int) -> np.ndarray:
        return librosa.feature.mfcc(y=audio, sr=sr, n_mfcc=13).mean(axis=1)
