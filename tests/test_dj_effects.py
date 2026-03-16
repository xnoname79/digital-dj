"""Tests for DJ audio effects."""

import numpy as np
import pytest

from dj.effects import LowPassFilter, HighPassFilter, PitchShifter, Echo, Reverb


def _make_chunk(n_samples: int = 512, freq: float = 440.0, sr: int = 44100) -> np.ndarray:
    """Generate a stereo sine wave chunk."""
    t = np.arange(n_samples) / sr
    mono = (0.5 * np.sin(2 * np.pi * freq * t)).astype(np.float32)
    return np.column_stack([mono, mono])


class TestLowPassFilter:
    def test_passthrough_when_fully_open(self):
        lpf = LowPassFilter()
        chunk = _make_chunk()
        result = lpf.process(chunk, cutoff_norm=1.0)
        # Should return original chunk when filter is fully open
        np.testing.assert_array_equal(result, chunk)

    def test_attenuates_high_freq(self):
        lpf = LowPassFilter()
        chunk = _make_chunk(freq=10000)  # High frequency
        result = lpf.process(chunk, cutoff_norm=0.1)  # Low cutoff
        assert np.max(np.abs(result)) < np.max(np.abs(chunk))

    def test_output_shape(self):
        lpf = LowPassFilter()
        chunk = _make_chunk(256)
        result = lpf.process(chunk, cutoff_norm=0.5)
        assert result.shape == chunk.shape
        assert result.dtype == np.float32


class TestHighPassFilter:
    def test_passthrough_when_off(self):
        hpf = HighPassFilter()
        chunk = _make_chunk()
        result = hpf.process(chunk, cutoff_norm=0.0)
        # Should return original chunk when filter is off
        np.testing.assert_array_equal(result, chunk)

    def test_attenuates_low_freq(self):
        hpf = HighPassFilter()
        chunk = _make_chunk(freq=100)  # Low frequency
        result = hpf.process(chunk, cutoff_norm=0.9)  # High cutoff
        assert np.max(np.abs(result)) < np.max(np.abs(chunk))

    def test_output_shape(self):
        hpf = HighPassFilter()
        chunk = _make_chunk(256)
        result = hpf.process(chunk, cutoff_norm=0.5)
        assert result.shape == chunk.shape
        assert result.dtype == np.float32


class TestPitchShifter:
    def test_no_shift(self):
        ps = PitchShifter()
        chunk = _make_chunk()
        result, extra = ps.process(chunk, pitch_norm=0.0, get_extra_samples=None)
        np.testing.assert_array_equal(result, chunk)

    def test_output_shape(self):
        ps = PitchShifter()
        chunk = _make_chunk(256)
        result, _ = ps.process(chunk, pitch_norm=0.5, get_extra_samples=lambda n: np.zeros((n, 2), dtype=np.float32))
        assert result.shape == chunk.shape


class TestEcho:
    def test_dry_when_wet_zero(self):
        echo = Echo()
        chunk = _make_chunk()
        result = echo.process(chunk, wet=0.0, delay_norm=0.5)
        np.testing.assert_array_equal(result, chunk)

    def test_echo_adds_signal(self):
        echo = Echo()
        chunk = _make_chunk(1024)
        # First pass fills the delay buffer
        echo.process(chunk, wet=0.5, delay_norm=0.3)
        # Second pass should have echo mixed in
        result = echo.process(chunk, wet=0.5, delay_norm=0.3)
        # Output should differ from input (echo is mixed in)
        assert not np.array_equal(result, chunk)

    def test_output_shape(self):
        echo = Echo()
        chunk = _make_chunk(256)
        result = echo.process(chunk, wet=0.3, delay_norm=0.5)
        assert result.shape == chunk.shape


class TestReverb:
    def test_output_shape(self):
        rev = Reverb()
        chunk = _make_chunk(256)
        result = rev.process(chunk, freeze=False)
        assert result.shape == chunk.shape

    def test_reverb_modifies_signal(self):
        rev = Reverb()
        chunk = _make_chunk(512)
        result = rev.process(chunk, freeze=False)
        # Reverb should modify the signal
        assert not np.array_equal(result, chunk)

    def test_freeze_mode(self):
        rev = Reverb()
        chunk = _make_chunk(512)
        # Process once to fill buffers
        rev.process(chunk, freeze=False)
        # Freeze
        result = rev.process(chunk, freeze=True)
        assert result.shape == chunk.shape
