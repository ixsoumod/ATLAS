"""
Détection d'événements acoustiques.

Classifie le signal en :
  SILENCE    — niveau sous le seuil
  SPEECH     — énergie concentrée dans la bande vocale (300–3400 Hz)
  ALARM      — composante étroite et dominante (sirène, bip répétitif)
  IMPACT     — burst d'énergie soudain et broadband (choc, explosion)
  BACKGROUND — bruit stationnaire (ventilation, extérieur)
  UNKNOWN    — aucune catégorie claire

Aucune dépendance externe — numpy seulement.
"""

import logging
from dataclasses import dataclass
from enum import Enum

import numpy as np

logger = logging.getLogger(__name__)


class AcousticEvent(str, Enum):
    SILENCE = "silence"
    SPEECH = "speech"
    ALARM = "alarm"
    IMPACT = "impact"
    BACKGROUND = "background"
    UNKNOWN = "unknown"


@dataclass
class AnomalyResult:
    event: AcousticEvent
    confidence: float
    energy_dbfs: float
    details: dict


class AnomalyDetector:
    """
    Détecteur d'événements acoustiques basé sur des règles fréquentielles.
    Aucune dépendance externe — fonctionne avec numpy seul.
    """

    SILENCE_DBFS = -50.0
    IMPACT_DELTA_DB = 20.0      # hausse d'énergie soudaine → impact
    ALARM_PEAK_RATIO = 25.0     # ratio pic/moyenne dans le spectre → alarme

    def __init__(self, sample_rate: int = 16_000):
        self.sample_rate = sample_rate
        self._prev_energy: float = self.SILENCE_DBFS  # initialisation à seuil silence

    def detect(self, audio: np.ndarray) -> AnomalyResult:
        if audio.ndim > 1:
            audio = audio.mean(axis=1)

        energy = self._energy_dbfs(audio)
        spectrum = np.abs(np.fft.rfft(audio))
        freqs = np.fft.rfftfreq(len(audio), 1.0 / self.sample_rate)

        result = self._classify(audio, energy, spectrum, freqs)
        self._prev_energy = energy
        return result

    def _classify(
        self,
        audio: np.ndarray,
        energy: float,
        spectrum: np.ndarray,
        freqs: np.ndarray,
    ) -> AnomalyResult:

        def make(event, conf, **details):
            return AnomalyResult(event=event, confidence=conf, energy_dbfs=energy, details=details)

        if energy < self.SILENCE_DBFS:
            return make(AcousticEvent.SILENCE, 0.95)

        delta = energy - self._prev_energy
        # Impact : burst soudain depuis un état non-silencieux, signal broadband
        if delta > self.IMPACT_DELTA_DB and self._prev_energy > self.SILENCE_DBFS:
            flatness = self._spectral_flatness(spectrum)
            if flatness > 0.25:
                return make(AcousticEvent.IMPACT,
                            float(np.clip(0.5 + flatness, 0, 0.98)),
                            energy_delta_db=round(delta, 1),
                            spectral_flatness=round(flatness, 3))

        # Alarme : composante étroite dominante entre 500 Hz et 4 kHz
        alarm_conf = self._alarm_confidence(spectrum, freqs)
        if alarm_conf > 0.55:
            return make(AcousticEvent.ALARM, alarm_conf, alarm_score=round(alarm_conf, 3))

        # Parole : énergie concentrée dans la bande téléphonique
        speech_conf = self._speech_confidence(spectrum, freqs)
        if speech_conf > 0.45:
            return make(AcousticEvent.SPEECH, speech_conf, speech_score=round(speech_conf, 3))

        # Bruit de fond : signal stationnaire
        stat = self._stationarity(audio)
        if stat > 0.70:
            return make(AcousticEvent.BACKGROUND, stat)

        return make(AcousticEvent.UNKNOWN, 0.3)

    # ------------------------------------------------------------------
    # Descripteurs fréquentiels
    # ------------------------------------------------------------------

    def _energy_dbfs(self, audio: np.ndarray) -> float:
        rms = float(np.sqrt(np.mean(audio ** 2)))
        return float(20 * np.log10(rms + 1e-10))

    def _spectral_flatness(self, spectrum: np.ndarray) -> float:
        s = spectrum + 1e-10
        return float(np.exp(np.mean(np.log(s))) / np.mean(s))

    def _alarm_confidence(self, spectrum: np.ndarray, freqs: np.ndarray) -> float:
        mask = (freqs >= 500) & (freqs <= 4_000)
        sub = spectrum[mask]
        if len(sub) == 0:
            return 0.0
        ratio = float(np.max(sub) / (np.mean(sub) + 1e-10))
        return float(np.clip((ratio - 5) / (self.ALARM_PEAK_RATIO - 5), 0.0, 1.0))

    def _speech_confidence(self, spectrum: np.ndarray, freqs: np.ndarray) -> float:
        speech_mask = (freqs >= 300) & (freqs <= 3_400)
        total = np.sum(spectrum ** 2) + 1e-10
        speech = np.sum(spectrum[speech_mask] ** 2)
        return float(np.clip(speech / total, 0.0, 1.0))

    def _stationarity(self, audio: np.ndarray) -> float:
        frames = np.array_split(audio, 4)
        energies = [float(np.sqrt(np.mean(f ** 2))) for f in frames]
        mean = np.mean(energies)
        if mean < 1e-10:
            return 1.0
        cv = float(np.std(energies) / mean)
        return float(np.clip(1.0 - cv, 0.0, 1.0))
