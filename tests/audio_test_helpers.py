"""Helpers that build real PCM test signals (no external audio files)."""
import math
import struct


def sine_pcm(amplitude: int = 10000, samples: int = 1000, freq: float = 440.0,
             rate: int = 16000) -> bytes:
    """16-bit little-endian mono PCM of a sine wave."""
    return b"".join(
        struct.pack("<h", int(amplitude * math.sin(2 * math.pi * freq * i / rate)))
        for i in range(samples))
