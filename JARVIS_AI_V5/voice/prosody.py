"""
Analyse de l'intonation d'une phrase à partir du signal audio réel.

Mesures calculées sur les échantillons capturés :
* hauteur de voix (fréquence fondamentale, autocorrélation sur des trames de 30 ms) ;
* intensité moyenne des trames voisées ;
* étendue de la hauteur (en demi-tons) : voix monotone ou animée ;
* pente de la hauteur sur la fin de la phrase : montante = question, descendante = affirmation.

Le libellé qui en découle (interrogative, enthousiaste, douce, affirmative, neutre) est une
heuristique fondée sur ces mesures. Ce n'est pas une reconnaissance d'émotion : il est présenté
comme tel dans l'interface et ne sert qu'à adapter le ton de la réponse.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

FRAME_S = 0.03
FMIN_HZ = 70.0
FMAX_HZ = 350.0
MIN_DURATION_S = 0.3
MIN_VOICED_FRAMES = 5
RISING_SLOPE_ST_PER_S = 3.0      # pente finale au-dessus de laquelle la phrase est montante
FALLING_SLOPE_ST_PER_S = -3.0
LIVELY_RANGE_ST = 7.0            # étendue de hauteur d'une voix animée
LIVELY_LOUDNESS = 0.12
SOFT_LOUDNESS = 0.06


@dataclass(frozen=True)
class Prosody:
    duration_s: float
    loudness: float              # intensité moyenne des trames voisées (0 à 1)
    pitch_hz: float | None       # hauteur médiane
    pitch_range_st: float        # étendue de la hauteur (demi-tons)
    end_slope_st: float          # pente de la hauteur sur la fin de phrase (demi-tons par seconde)
    voiced_frames: int
    label: str

    def summary(self) -> str:
        if self.label == "indéterminée":
            return "intonation indéterminée (phrase trop courte ou trop faible)"
        pitch = f"{self.pitch_hz:.0f} Hz" if self.pitch_hz else "n/d"
        return (f"{self.label} · hauteur {pitch} · étendue {self.pitch_range_st:.1f} demi-tons · "
                f"pente finale {self.end_slope_st:+.1f} demi-tons/s")


UNDETERMINED = "indéterminée"


def analyse(raw: bytes, sample_rate: int, sample_width: int = 2) -> Prosody:
    """Analyse des échantillons PCM little-endian mono."""
    if sample_width != 2 or sample_rate <= 0 or not raw:
        return _undetermined(0.0)
    samples = np.frombuffer(raw[: len(raw) // 2 * 2], dtype="<i2").astype(np.float64) / 32768.0
    duration = len(samples) / float(sample_rate)
    frame = int(sample_rate * FRAME_S)
    if frame <= 0 or len(samples) < frame * MIN_VOICED_FRAMES:
        return _undetermined(duration)

    n_frames = len(samples) // frame
    frames = samples[: n_frames * frame].reshape(n_frames, frame)
    rms = np.sqrt(np.mean(frames ** 2, axis=1))
    if rms.max() <= 0:
        return _undetermined(duration)

    lag_min = max(1, int(sample_rate / FMAX_HZ))
    lag_max = min(frame - 1, int(sample_rate / FMIN_HZ))
    pitches = np.full(n_frames, np.nan)
    candidates = rms > max(0.01, 0.15 * rms.max())
    for i in np.nonzero(candidates)[0]:
        f = frames[i] - frames[i].mean()
        ac = np.correlate(f, f, mode="full")[frame - 1:]
        if ac[0] <= 0 or lag_max <= lag_min:
            continue
        window = ac[lag_min:lag_max + 1]
        best = int(np.argmax(window)) + lag_min
        if ac[best] / ac[0] >= 0.35:               # clearly periodic = voiced
            pitches[i] = sample_rate / best

    voiced = ~np.isnan(pitches)
    n_voiced = int(voiced.sum())
    if n_voiced < MIN_VOICED_FRAMES or duration < MIN_DURATION_S:
        return _undetermined(duration, n_voiced)

    voiced_pitch = pitches[voiced]
    median = float(np.median(voiced_pitch))
    semitones = 12.0 * np.log2(voiced_pitch / median)
    pitch_range = float(np.percentile(semitones, 95) - np.percentile(semitones, 5))

    times = np.nonzero(voiced)[0] * FRAME_S
    tail = int(len(times) * 0.6)                  # last 40 % of the voiced frames
    end_slope = float(np.polyfit(times[tail:], semitones[tail:], 1)[0]) if len(times) - tail >= 3 else 0.0

    loudness = float(np.mean(rms[voiced]))
    label = _label(end_slope, pitch_range, loudness)
    return Prosody(duration, loudness, median, pitch_range, end_slope, n_voiced, label)


def _label(end_slope: float, pitch_range: float, loudness: float) -> str:
    if end_slope > RISING_SLOPE_ST_PER_S:
        return "interrogative"
    if end_slope < FALLING_SLOPE_ST_PER_S:
        return "affirmative"
    if loudness > LIVELY_LOUDNESS and pitch_range > LIVELY_RANGE_ST:
        return "enthousiaste"
    if loudness < SOFT_LOUDNESS:
        return "douce"
    return "neutre"


def _undetermined(duration: float, voiced: int = 0) -> Prosody:
    return Prosody(duration, 0.0, None, 0.0, 0.0, voiced, UNDETERMINED)
