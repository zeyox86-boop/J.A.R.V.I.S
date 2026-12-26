"""Intonation analysis on synthesised voices whose pitch contour is known in advance."""
import numpy as np

from voice.prosody import analyse

RATE = 16000


def chirp(f0, f1, seconds, amplitude=0.2):
    """Voiced tone whose pitch goes linearly from f0 to f1 Hz."""
    n = int(RATE * seconds)
    t = np.arange(n) / RATE
    freq = f0 + (f1 - f0) * t / seconds
    phase = 2 * np.pi * np.cumsum(freq) / RATE
    wave = amplitude * np.sin(phase)
    # gentle amplitude envelope so the phrase has onset and offset
    env = np.minimum(1.0, np.minimum(t, seconds - t) / 0.05)
    return (wave * env * 32767).astype("<i2").tobytes()


def test_rising_pitch_at_end_is_interrogative():
    # 1.2 s: flat 150 Hz then rising to 260 Hz (typical yes/no question)
    rising = chirp(150, 150, 0.8) + chirp(150, 260, 0.6)
    result = analyse(rising, RATE)
    assert result.label == "interrogative"
    assert result.end_slope_st > 3.0


def test_falling_pitch_is_affirmative():
    falling = chirp(230, 120, 1.4)
    result = analyse(falling, RATE)
    assert result.label == "affirmative"
    assert result.end_slope_st < -3.0


def test_steady_voice_is_neutral():
    steady = chirp(170, 170, 1.5)
    result = analyse(steady, RATE)
    assert result.label == "neutre"
    assert abs(result.pitch_hz - 170) < 8


def test_quiet_voice_is_soft():
    soft = chirp(170, 170, 1.5, amplitude=0.04)
    assert analyse(soft, RATE).label == "douce"


def test_silence_and_short_sounds_are_undetermined():
    assert analyse(b"\x00\x00" * RATE, RATE).label == "indéterminée"
    assert analyse(chirp(170, 170, 0.1), RATE).label == "indéterminée"
    assert analyse(b"", RATE).label == "indéterminée"


def test_wrong_sample_width_is_undetermined():
    assert analyse(bytes(3200), RATE, sample_width=1).label == "indéterminée"


def test_summary_is_french_and_readable():
    text = analyse(chirp(150, 260, 1.4), RATE).summary()
    assert "interrogative" in text and "Hz" in text
