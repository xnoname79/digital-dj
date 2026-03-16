"""
DJ audio engine: loads audio files, plays through effects chain via pygame.mixer.

Uses a background thread that processes audio in chunks, applies effects,
and feeds processed audio to pygame for playback.
"""

import numpy as np
import threading
import time

import dj_config as cfg

try:
    import soundfile as sf
except ImportError:
    sf = None

try:
    import pygame
    import pygame.mixer
except ImportError:
    pygame = None

from .effects import LowPassFilter, HighPassFilter, PitchShifter, Echo, Reverb
from .gesture_interpreter import DJControlState


class DJAudioEngine:
    """Streams audio with real-time gesture-controlled effects via pygame."""

    # Process audio in chunks of this many seconds, queuing to pygame
    CHUNK_DURATION = 0.1  # seconds per chunk (smaller = smoother effect changes)

    def __init__(self, sample_rate: int = cfg.DJ_SAMPLE_RATE,
                 buffer_size: int = cfg.DJ_BUFFER_SIZE):
        self.sample_rate = sample_rate
        self.buffer_size = buffer_size

        # Audio data — Deck A (primary)
        self._audio_data: np.ndarray | None = None  # Full track (stereo float32)
        self._playhead: int = 0
        self._total_samples: int = 0
        self._filename: str = ""

        # Audio data — Deck B
        self._audio_data_b: np.ndarray | None = None
        self._playhead_b: int = 0
        self._total_samples_b: int = 0
        self._filename_b: str = ""

        # Control state (written from main thread, read from playback thread)
        self._control = DJControlState()
        self._lock = threading.Lock()

        # Effects chain
        self._lowpass = LowPassFilter(sample_rate)
        self._highpass = HighPassFilter(sample_rate)
        self._pitch = PitchShifter()
        self._echo = Echo(sample_rate)
        self._reverb = Reverb(sample_rate)

        # Previous volume for smooth ramping
        self._prev_volume: float = 0.8

        # Loop
        self._loop_start: int = -1
        self._loop_end: int = -1

        # Playback
        self._playing = False
        self._play_thread: threading.Thread | None = None
        self._pygame_initialized = False

    def _init_pygame(self):
        """Initialize pygame mixer."""
        if pygame is None:
            print("pygame not available")
            return False
        if self._pygame_initialized:
            return True
        try:
            pygame.mixer.init(
                frequency=self.sample_rate,
                size=-16,  # 16-bit signed
                channels=2,
                buffer=self.buffer_size,
            )
            # Reserve channel 0 for music playback
            pygame.mixer.set_num_channels(4)
            self._pygame_initialized = True
            print(f"pygame.mixer initialized (sr={self.sample_rate}, buf={self.buffer_size})")
            return True
        except Exception as e:
            print(f"Failed to init pygame.mixer: {e}")
            return False

    @property
    def is_loaded(self) -> bool:
        return self._audio_data is not None

    @property
    def is_loaded_b(self) -> bool:
        return self._audio_data_b is not None

    @property
    def filename(self) -> str:
        return self._filename

    @property
    def filename_b(self) -> str:
        return self._filename_b

    @property
    def playhead_norm(self) -> float:
        if self._total_samples == 0:
            return 0.0
        return self._playhead / self._total_samples

    @property
    def duration_seconds(self) -> float:
        if self._total_samples == 0:
            return 0.0
        return self._total_samples / self.sample_rate

    @property
    def position_seconds(self) -> float:
        return self._playhead / self.sample_rate

    def load_file(self, path: str, deck: str = "a") -> bool:
        """Load an audio file into deck A or B. Returns True on success."""
        if deck == "a":
            self.stop()

        try:
            if path.lower().endswith('.mp3'):
                data = self._load_mp3(path)
            else:
                data = self._load_soundfile(path)

            if data is None:
                return False

            filename = path.split("/")[-1].split("\\")[-1]

            if deck == "b":
                self._audio_data_b = data
                self._total_samples_b = len(data)
                self._playhead_b = 0
                self._filename_b = filename
                print(f"Deck B loaded: {filename} ({len(data)} samples, "
                      f"{len(data) / self.sample_rate:.1f}s)")
            else:
                self._audio_data = data
                self._total_samples = len(data)
                self._playhead = 0
                self._filename = filename
                print(f"Deck A loaded: {filename} ({len(data)} samples, "
                      f"{len(data) / self.sample_rate:.1f}s)")
                # Reset effects
                self._lowpass = LowPassFilter(self.sample_rate)
                self._highpass = HighPassFilter(self.sample_rate)
                self._pitch = PitchShifter()
                self._echo = Echo(self.sample_rate)
                self._reverb = Reverb(self.sample_rate)

            return True

        except Exception as e:
            print(f"Error loading file: {e}")
            import traceback
            traceback.print_exc()
            return False

    def _load_soundfile(self, path: str) -> np.ndarray | None:
        if sf is None:
            print("soundfile not available")
            return None

        data, file_sr = sf.read(path, dtype='float32', always_2d=True)

        # Resample if needed
        if file_sr != self.sample_rate:
            ratio = self.sample_rate / file_sr
            n_out = int(len(data) * ratio)
            indices = np.linspace(0, len(data) - 1, n_out)
            left = np.interp(indices, np.arange(len(data)), data[:, 0])
            right = np.interp(indices, np.arange(len(data)), data[:, -1])
            data = np.column_stack([left, right]).astype(np.float32)

        # Ensure stereo
        if data.ndim == 1:
            data = np.column_stack([data, data])
        elif data.shape[1] == 1:
            data = np.column_stack([data[:, 0], data[:, 0]])
        elif data.shape[1] > 2:
            data = data[:, :2]

        return data

    def _load_mp3(self, path: str) -> np.ndarray | None:
        """Load MP3 via pydub (requires ffmpeg)."""
        try:
            from pydub import AudioSegment
        except ImportError:
            print("pydub not available for MP3 loading")
            return self._load_soundfile(path)

        audio = AudioSegment.from_mp3(path)
        audio = audio.set_frame_rate(self.sample_rate).set_channels(2)
        samples = np.array(audio.get_array_of_samples(), dtype=np.float32)
        samples /= 32768.0
        samples = samples.reshape((-1, 2))
        return samples

    def start(self):
        """Start audio playback."""
        if self._audio_data is None and self._audio_data_b is None:
            print("No audio data to play")
            return

        if not self._init_pygame():
            return

        self._playing = True
        self._play_thread = threading.Thread(target=self._playback_loop, daemon=True)
        self._play_thread.start()
        print("Playback started")

    def stop(self):
        """Stop audio playback."""
        self._playing = False
        if self._play_thread is not None:
            self._play_thread.join(timeout=2.0)
            self._play_thread = None
        if self._pygame_initialized:
            pygame.mixer.stop()

    def _process_chunk(self, chunk_samples: int, ctrl: DJControlState) -> np.ndarray:
        """Read audio from both decks, mix, apply effects, return int16 buffer."""
        # Scratch: modify playhead speed
        scratch = ctrl.scratch_speed
        if abs(scratch) > 0.05:
            advance = int(chunk_samples * (1.0 + scratch * 2.0))
        else:
            advance = chunk_samples

        # Read chunk from Deck A
        read_samples = max(abs(advance), 1)
        chunk_a = self._get_chunk(read_samples) if self._audio_data is not None else np.zeros((read_samples, 2), dtype=np.float32)

        # Read chunk from Deck B
        chunk_b = self._get_chunk_b(read_samples) if self._audio_data_b is not None else np.zeros((read_samples, 2), dtype=np.float32)

        # Crossfade mix
        cf = ctrl.crossfade
        if cf <= 0.01:
            chunk = chunk_a
        elif cf >= 0.99:
            chunk = chunk_b
        else:
            gain_a = np.cos(cf * np.pi / 2)
            gain_b = np.sin(cf * np.pi / 2)
            chunk = (chunk_a * gain_a + chunk_b * gain_b).astype(np.float32)

        # Reverse audio when scratching backward
        if advance < 0:
            chunk = chunk[::-1].copy()

        # Advance Deck A playhead (with loop support)
        self._playhead += advance
        if self.loop_active:
            loop_len = self._loop_end - self._loop_start
            if self._playhead >= self._loop_end:
                self._playhead = self._loop_start + (self._playhead - self._loop_end) % loop_len
            elif self._playhead < self._loop_start:
                self._playhead = self._loop_end - (self._loop_start - self._playhead) % loop_len
        else:
            if self._playhead >= self._total_samples:
                self._playhead %= self._total_samples
            elif self._playhead < 0:
                self._playhead %= self._total_samples

        # Advance Deck B playhead
        if self._audio_data_b is not None:
            self._playhead_b += chunk_samples
            if self._playhead_b >= self._total_samples_b:
                self._playhead_b %= self._total_samples_b

        # Apply effects chain
        # 1. Pitch shift
        if abs(ctrl.pitch_shift) >= 0.05:
            chunk, _ = self._pitch.process(
                chunk, ctrl.pitch_shift, self._get_extra_samples
            )

        # 2. Low-pass filter
        if ctrl.lowpass_cutoff < 0.99:
            chunk = self._lowpass.process(chunk, ctrl.lowpass_cutoff)

        # 3. High-pass filter
        if ctrl.highpass_cutoff > 0.01:
            chunk = self._highpass.process(chunk, ctrl.highpass_cutoff)

        # Clip after filters to prevent feeding overflow into echo/reverb
        np.clip(chunk, -1.0, 1.0, out=chunk)

        # 4. Echo (with optional beat sync)
        if ctrl.echo_wet > 0.01:
            delay_norm = ctrl.echo_delay_norm
            if ctrl.bpm > 0:
                delay_norm = self._beat_sync_delay(ctrl.bpm, ctrl.echo_delay_norm)
            chunk = self._echo.process(chunk, ctrl.echo_wet, delay_norm)

        # 5. Reverb
        if ctrl.reverb_freeze:
            chunk = self._reverb.process(chunk, freeze=True)

        # 6. Volume + mute (smooth ramp to avoid clicks)
        target_vol = 0.0 if ctrl.is_muted else ctrl.volume
        if abs(target_vol - self._prev_volume) > 0.001:
            ramp = np.linspace(self._prev_volume, target_vol, len(chunk), dtype=np.float32)
            chunk = chunk * ramp[:, np.newaxis]
        else:
            chunk = chunk * target_vol
        self._prev_volume = target_vol

        # Final clip
        np.clip(chunk, -1.0, 1.0, out=chunk)

        return (chunk * 32767).astype(np.int16)

    def _playback_loop(self):
        """Background thread: double-buffered playback for gapless audio."""
        chunk_samples = int(self.sample_rate * self.CHUNK_DURATION)
        channel = pygame.mixer.Channel(0)

        print(f"Playback loop started (chunk={chunk_samples} samples, {self.CHUNK_DURATION}s)")

        # Pre-process first chunk
        with self._lock:
            ctrl = self._control
        first_data = self._process_chunk(chunk_samples, ctrl)
        first_sound = pygame.mixer.Sound(buffer=first_data.tobytes())
        channel.play(first_sound)

        while self._playing and (self._audio_data is not None or self._audio_data_b is not None):
            with self._lock:
                ctrl = self._control

            if not ctrl.is_playing:
                # Pause: wait until unpaused
                channel.pause()
                while not ctrl.is_playing and self._playing:
                    time.sleep(0.05)
                    with self._lock:
                        ctrl = self._control
                if self._playing:
                    channel.unpause()
                continue

            # Process next chunk while current one is still playing
            try:
                int_data = self._process_chunk(chunk_samples, ctrl)
                next_sound = pygame.mixer.Sound(buffer=int_data.tobytes())
            except Exception as e:
                print(f"Effect processing error: {e}")
                time.sleep(0.05)
                continue

            # Queue next chunk — pygame will start it immediately when current finishes
            # This eliminates the gap between chunks
            channel.queue(next_sound)

            # Wait until the queued sound starts playing (current chunk finished)
            # channel.get_queue() returns None once the queued sound becomes current
            while channel.get_queue() is not None and self._playing:
                time.sleep(0.005)

            if not self._playing:
                break

        channel.stop()
        print("Playback loop ended")

    def update_controls(self, state: DJControlState):
        """Thread-safe control update from main thread."""
        with self._lock:
            self._control = state

    @property
    def loop_active(self) -> bool:
        return self._loop_start >= 0 and self._loop_end > self._loop_start

    def set_loop_start(self):
        """Set loop start to current playhead."""
        self._loop_start = self._playhead
        self._loop_end = -1
        print(f"Loop start: {self._loop_start} ({self._loop_start / self.sample_rate:.1f}s)")

    def set_loop_end(self):
        """Set loop end to current playhead and activate loop."""
        if self._loop_start >= 0 and self._playhead > self._loop_start:
            self._loop_end = self._playhead
            print(f"Loop end: {self._loop_end} ({self._loop_end / self.sample_rate:.1f}s), "
                  f"length: {(self._loop_end - self._loop_start) / self.sample_rate:.1f}s")

    def clear_loop(self):
        """Clear loop markers."""
        self._loop_start = -1
        self._loop_end = -1
        print("Loop cleared")

    def seek(self, position_norm: float):
        """Seek to position (0-1)."""
        self._playhead = int(position_norm * self._total_samples)
        self._playhead = max(0, min(self._playhead, self._total_samples - 1))

    def _get_chunk(self, n_samples: int) -> np.ndarray:
        """Read n_samples from audio data at current playhead."""
        if self._audio_data is None:
            return np.zeros((n_samples, 2), dtype=np.float32)

        end = self._playhead + n_samples
        if end <= self._total_samples:
            chunk = self._audio_data[self._playhead:end]
        else:
            remaining = end - self._total_samples
            chunk = np.vstack([
                self._audio_data[self._playhead:],
                self._audio_data[:remaining],
            ])
        return chunk.copy()

    def _get_chunk_b(self, n_samples: int) -> np.ndarray:
        """Read n_samples from Deck B audio data."""
        if self._audio_data_b is None:
            return np.zeros((n_samples, 2), dtype=np.float32)

        end = self._playhead_b + n_samples
        if end <= self._total_samples_b:
            chunk = self._audio_data_b[self._playhead_b:end]
        else:
            remaining = end - self._total_samples_b
            chunk = np.vstack([
                self._audio_data_b[self._playhead_b:],
                self._audio_data_b[:remaining],
            ])
        return chunk.copy()

    def _beat_sync_delay(self, bpm: float, delay_norm: float) -> float:
        """Snap echo delay to nearest beat subdivision based on BPM."""
        beat_ms = 60000.0 / bpm  # ms per beat
        # Beat subdivisions: 1/1, 1/2, 1/4, 1/8, 1/16
        subdivisions = [beat_ms, beat_ms / 2, beat_ms / 4, beat_ms / 8, beat_ms / 16]
        # Map delay_norm to target ms
        target_ms = cfg.DJ_ECHO_MIN_MS + delay_norm * (cfg.DJ_ECHO_MAX_MS - cfg.DJ_ECHO_MIN_MS)
        # Find nearest subdivision within echo range
        valid = [s for s in subdivisions if cfg.DJ_ECHO_MIN_MS <= s <= cfg.DJ_ECHO_MAX_MS]
        if not valid:
            return delay_norm
        best = min(valid, key=lambda s: abs(s - target_ms))
        # Convert back to norm
        return (best - cfg.DJ_ECHO_MIN_MS) / (cfg.DJ_ECHO_MAX_MS - cfg.DJ_ECHO_MIN_MS)

    def _get_extra_samples(self, n: int) -> np.ndarray:
        """Get extra samples for pitch shifter."""
        if self._audio_data is None:
            return np.zeros((n, 2), dtype=np.float32)
        start = self._playhead + int(self.sample_rate * self.CHUNK_DURATION)
        end = start + n
        if end <= self._total_samples:
            return self._audio_data[start:end].copy()
        return np.zeros((n, 2), dtype=np.float32)

    def get_waveform_data(self, num_points: int = 500) -> np.ndarray:
        """Get downsampled amplitude envelope for waveform display."""
        if self._audio_data is None:
            return np.zeros(num_points, dtype=np.float32)

        n = len(self._audio_data)
        window = max(1, n // num_points)
        points = []
        for i in range(0, n, window):
            seg = self._audio_data[i:i + window]
            points.append(np.max(np.abs(seg)))
            if len(points) >= num_points:
                break

        result = np.array(points[:num_points], dtype=np.float32)
        if len(result) < num_points:
            result = np.pad(result, (0, num_points - len(result)))
        return result

    def shutdown(self):
        """Clean up."""
        self.stop()
        if self._pygame_initialized:
            pygame.mixer.quit()
            self._pygame_initialized = False
