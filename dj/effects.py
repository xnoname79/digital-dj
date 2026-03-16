"""
Real-time audio effects for DJ Digital.
Each effect processes audio chunks in the sounddevice callback.
"""

import numpy as np
from scipy.signal import butter, sosfilt

import dj_config as cfg


class LowPassFilter:
    """Biquad IIR low-pass filter with smooth cutoff sweeping."""

    def __init__(self, sample_rate: int = cfg.DJ_SAMPLE_RATE):
        self.sample_rate = sample_rate
        self._current_cutoff_hz = cfg.DJ_FILTER_MAX_HZ
        self._sos = None
        self._zi_left = None
        self._zi_right = None
        self._update_coefficients(cfg.DJ_FILTER_MAX_HZ)

    def _update_coefficients(self, cutoff_hz: float):
        cutoff_hz = max(cfg.DJ_FILTER_MIN_HZ, min(cfg.DJ_FILTER_MAX_HZ, cutoff_hz))
        nyquist = self.sample_rate / 2
        # Clamp just below Nyquist
        norm_cutoff = min(cutoff_hz / nyquist, 0.99)
        self._sos = butter(4, norm_cutoff, btype='low', output='sos')
        self._current_cutoff_hz = cutoff_hz

    def process(self, chunk: np.ndarray, cutoff_norm: float) -> np.ndarray:
        """
        Process stereo chunk with low-pass filter.
        cutoff_norm: 0.0 (200Hz) to 1.0 (20kHz)
        """
        # Map normalized value to Hz (logarithmic scale for natural feel)
        log_min = np.log10(cfg.DJ_FILTER_MIN_HZ)
        log_max = np.log10(cfg.DJ_FILTER_MAX_HZ)
        cutoff_hz = 10 ** (log_min + cutoff_norm * (log_max - log_min))

        # Only recompute if cutoff changed significantly
        if abs(cutoff_hz - self._current_cutoff_hz) > 10:
            self._update_coefficients(cutoff_hz)
            # Keep filter state (zi) — do NOT reset, to avoid clicks/pops

        if cutoff_hz >= cfg.DJ_FILTER_MAX_HZ - 50:
            return chunk  # Bypass when fully open

        # Process each channel separately to maintain state
        left = chunk[:, 0].copy()
        right = chunk[:, 1].copy()

        if self._zi_left is None:
            self._zi_left = np.zeros((self._sos.shape[0], 2))
        if self._zi_right is None:
            self._zi_right = np.zeros((self._sos.shape[0], 2))

        left, self._zi_left = sosfilt(self._sos, left, zi=self._zi_left)
        right, self._zi_right = sosfilt(self._sos, right, zi=self._zi_right)

        result = np.column_stack([left, right]).astype(np.float32)
        return result


class HighPassFilter:
    """Biquad IIR high-pass filter with smooth cutoff sweeping."""

    def __init__(self, sample_rate: int = cfg.DJ_SAMPLE_RATE):
        self.sample_rate = sample_rate
        self._current_cutoff_hz = cfg.DJ_HPF_MIN_HZ
        self._sos = None
        self._zi_left = None
        self._zi_right = None
        self._update_coefficients(cfg.DJ_HPF_MIN_HZ)

    def _update_coefficients(self, cutoff_hz: float):
        cutoff_hz = max(cfg.DJ_HPF_MIN_HZ, min(cfg.DJ_HPF_MAX_HZ, cutoff_hz))
        nyquist = self.sample_rate / 2
        norm_cutoff = max(cutoff_hz / nyquist, 0.001)
        self._sos = butter(4, norm_cutoff, btype='high', output='sos')
        self._current_cutoff_hz = cutoff_hz

    def process(self, chunk: np.ndarray, cutoff_norm: float) -> np.ndarray:
        """
        Process stereo chunk with high-pass filter.
        cutoff_norm: 0.0 (off/20Hz) to 1.0 (5kHz)
        """
        log_min = np.log10(cfg.DJ_HPF_MIN_HZ)
        log_max = np.log10(cfg.DJ_HPF_MAX_HZ)
        cutoff_hz = 10 ** (log_min + cutoff_norm * (log_max - log_min))

        if abs(cutoff_hz - self._current_cutoff_hz) > 10:
            self._update_coefficients(cutoff_hz)
            # Keep filter state (zi) — do NOT reset, to avoid clicks/pops

        if cutoff_hz <= cfg.DJ_HPF_MIN_HZ + 5:
            return chunk  # Bypass when fully off

        left = chunk[:, 0].copy()
        right = chunk[:, 1].copy()

        if self._zi_left is None:
            self._zi_left = np.zeros((self._sos.shape[0], 2))
        if self._zi_right is None:
            self._zi_right = np.zeros((self._sos.shape[0], 2))

        left, self._zi_left = sosfilt(self._sos, left, zi=self._zi_left)
        right, self._zi_right = sosfilt(self._sos, right, zi=self._zi_right)

        return np.column_stack([left, right]).astype(np.float32)


class PitchShifter:
    """Simple pitch shift via resampling (changes both pitch and speed like vinyl)."""

    def __init__(self):
        self._remainder = np.zeros((0, 2), dtype=np.float32)

    def process(self, chunk: np.ndarray, pitch_norm: float, get_extra_samples) -> tuple[np.ndarray, int]:
        """
        Pitch shift by resampling.
        pitch_norm: -1.0 to +1.0 → maps to -/+ DJ_PITCH_RANGE_SEMITONES
        get_extra_samples: callable(n) to get additional samples from the source
        Returns: (processed_chunk, samples_consumed_extra)

        For simplicity in this version, we adjust playhead speed instead.
        """
        if abs(pitch_norm) < 0.05:
            return chunk, 0  # No pitch shift needed

        semitones = pitch_norm * cfg.DJ_PITCH_RANGE_SEMITONES
        ratio = 2.0 ** (semitones / 12.0)

        # We need ratio * len(chunk) source samples to produce len(chunk) output samples
        n_out = len(chunk)
        n_in_needed = int(np.ceil(n_out * ratio))

        # Prepend remainder from last call
        available = np.vstack([self._remainder, chunk]) if len(self._remainder) > 0 else chunk

        extra_consumed = 0
        if len(available) < n_in_needed and get_extra_samples is not None:
            extra_needed = n_in_needed - len(available)
            extra = get_extra_samples(extra_needed)
            if len(extra) > 0:
                available = np.vstack([available, extra])
                extra_consumed = len(extra)

        if len(available) < 2:
            return chunk, 0

        # Resample using linear interpolation
        actual_in = min(len(available), n_in_needed)
        indices = np.linspace(0, actual_in - 1, n_out)

        left = np.interp(indices, np.arange(actual_in), available[:actual_in, 0])
        right = np.interp(indices, np.arange(actual_in), available[:actual_in, 1])

        # Save unconsumed samples
        self._remainder = available[actual_in:].copy()

        result = np.column_stack([left, right]).astype(np.float32)
        return result, extra_consumed


class Echo:
    """Delay/echo effect with feedback."""

    def __init__(self, sample_rate: int = cfg.DJ_SAMPLE_RATE, max_delay_ms: int = cfg.DJ_ECHO_MAX_MS):
        max_samples = int(sample_rate * max_delay_ms / 1000)
        self._buffer = np.zeros((max_samples, 2), dtype=np.float32)
        self._write_pos = 0
        self._sample_rate = sample_rate

    def process(self, chunk: np.ndarray, wet: float, delay_norm: float) -> np.ndarray:
        """
        Apply echo effect (vectorized for performance).
        wet: 0.0 (dry) to ~0.7 (full echo)
        delay_norm: 0.0-1.0 maps to DJ_ECHO_MIN_MS..DJ_ECHO_MAX_MS
        """
        if wet < 0.01:
            return chunk

        delay_ms = cfg.DJ_ECHO_MIN_MS + delay_norm * (cfg.DJ_ECHO_MAX_MS - cfg.DJ_ECHO_MIN_MS)
        delay_samples = int(self._sample_rate * delay_ms / 1000)
        delay_samples = max(1, min(delay_samples, len(self._buffer)))

        n = len(chunk)
        buf_len = len(self._buffer)

        # Read delayed samples from buffer (vectorized)
        read_indices = np.arange(n)
        read_positions = (self._write_pos - delay_samples + read_indices) % buf_len
        delayed = self._buffer[read_positions]

        # Output = dry + wet * delayed
        output = chunk + wet * delayed

        # Write new values into buffer
        write_positions = (self._write_pos + read_indices) % buf_len
        self._buffer[write_positions] = chunk + cfg.DJ_ECHO_FEEDBACK * delayed

        self._write_pos = (self._write_pos + n) % buf_len

        # Soft-clip to prevent harsh distortion
        np.clip(output, -1.0, 1.0, out=output)
        return output.astype(np.float32)


class Reverb:
    """Simple Schroeder reverb (4 comb + 2 allpass filters)."""

    def __init__(self, sample_rate: int = cfg.DJ_SAMPLE_RATE):
        self._sample_rate = sample_rate
        # Comb filter delay times (in samples)
        comb_delays = [int(sample_rate * d / 1000) for d in [29.7, 37.1, 41.1, 43.7]]
        self._comb_buffers = [np.zeros((d, 2), dtype=np.float32) for d in comb_delays]
        self._comb_positions = [0] * 4
        self._comb_feedback = 0.84

        # Allpass filter delay times
        ap_delays = [int(sample_rate * d / 1000) for d in [5.0, 1.7]]
        self._ap_buffers = [np.zeros((d, 2), dtype=np.float32) for d in ap_delays]
        self._ap_positions = [0] * 2
        self._ap_gain = 0.7

        self._frozen_tail = None

    def _process_comb(self, chunk: np.ndarray, buf: np.ndarray, pos: int) -> tuple[np.ndarray, int]:
        """Process one comb filter (sample-by-sample, unavoidable due to feedback)."""
        buf_len = len(buf)
        n = len(chunk)
        comb_out = np.empty_like(chunk)
        fb = self._comb_feedback

        for i in range(n):
            delayed = buf[pos]
            buf[pos] = chunk[i] + fb * delayed
            comb_out[i] = delayed
            pos = (pos + 1) % buf_len

        return comb_out, pos

    def _process_allpass(self, data: np.ndarray, buf: np.ndarray, pos: int) -> tuple[np.ndarray, int]:
        """Process one allpass filter (sample-by-sample, unavoidable due to feedback)."""
        buf_len = len(buf)
        n = len(data)
        g = self._ap_gain
        output = np.empty_like(data)

        for i in range(n):
            delayed = buf[pos]
            buf[pos] = data[i] + g * delayed
            output[i] = delayed - g * data[i]
            pos = (pos + 1) % buf_len

        return output, pos

    def process(self, chunk: np.ndarray, freeze: bool) -> np.ndarray:
        """Apply reverb. If freeze=True, loop the reverb tail."""
        if freeze and self._frozen_tail is not None:
            n = len(chunk)
            tail_len = len(self._frozen_tail)
            if tail_len == 0:
                return chunk
            out = np.tile(self._frozen_tail, (n // tail_len + 1, 1))[:n]
            return (chunk * 0.3 + out * 0.7).astype(np.float32)

        # Scale input down to prevent accumulation clipping
        scaled_input = chunk * 0.5

        # Sum of 4 comb filters (parallel)
        output = np.zeros_like(chunk)
        for idx in range(4):
            comb_out, self._comb_positions[idx] = self._process_comb(
                scaled_input, self._comb_buffers[idx], self._comb_positions[idx]
            )
            output += comb_out
        output *= 0.25  # Average

        # Series of 2 allpass filters
        for idx in range(2):
            output, self._ap_positions[idx] = self._process_allpass(
                output, self._ap_buffers[idx], self._ap_positions[idx]
            )

        if freeze:
            self._frozen_tail = output[-min(len(output), 2048):].copy()

        # Mix and soft-clip
        result = chunk * 0.75 + output * 0.25
        np.clip(result, -1.0, 1.0, out=result)
        return result.astype(np.float32)
