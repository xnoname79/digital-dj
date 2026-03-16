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

from .effects import LowPassFilter, PitchShifter, Echo, Reverb
from .gesture_interpreter import DJControlState


class DJAudioEngine:
    """Streams audio with real-time gesture-controlled effects via pygame."""

    # Process audio in chunks of this many seconds, queuing to pygame
    CHUNK_DURATION = 0.5  # seconds per chunk

    def __init__(self, sample_rate: int = cfg.DJ_SAMPLE_RATE,
                 buffer_size: int = cfg.DJ_BUFFER_SIZE):
        self.sample_rate = sample_rate
        self.buffer_size = buffer_size

        # Audio data
        self._audio_data: np.ndarray | None = None  # Full track (stereo float32)
        self._playhead: int = 0
        self._total_samples: int = 0
        self._filename: str = ""

        # Control state (written from main thread, read from playback thread)
        self._control = DJControlState()
        self._lock = threading.Lock()

        # Effects chain
        self._lowpass = LowPassFilter(sample_rate)
        self._pitch = PitchShifter()
        self._echo = Echo(sample_rate)
        self._reverb = Reverb(sample_rate)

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
    def filename(self) -> str:
        return self._filename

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

    def load_file(self, path: str) -> bool:
        """Load an audio file. Returns True on success."""
        self.stop()

        try:
            if path.lower().endswith('.mp3'):
                data = self._load_mp3(path)
            else:
                data = self._load_soundfile(path)

            if data is None:
                return False

            self._audio_data = data
            self._total_samples = len(data)
            self._playhead = 0
            self._filename = path.split("/")[-1].split("\\")[-1]

            print(f"Loaded: {self._filename} ({self._total_samples} samples, "
                  f"{self._total_samples / self.sample_rate:.1f}s, "
                  f"peak={np.max(np.abs(data)):.3f})")

            # Reset effects
            self._lowpass = LowPassFilter(self.sample_rate)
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
        if self._audio_data is None:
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

    def _playback_loop(self):
        """Background thread: process chunks and queue to pygame."""
        chunk_samples = int(self.sample_rate * self.CHUNK_DURATION)
        channel = pygame.mixer.Channel(0)

        print(f"Playback loop started (chunk={chunk_samples} samples, {self.CHUNK_DURATION}s)")

        while self._playing and self._audio_data is not None:
            with self._lock:
                ctrl = self._control

            if not ctrl.is_playing:
                time.sleep(0.05)
                continue

            # Wait if channel is still playing previous chunk
            # Use a smaller wait to stay responsive to control changes
            while channel.get_busy() and self._playing:
                time.sleep(0.02)

            if not self._playing:
                break

            # Read chunk
            chunk = self._get_chunk(chunk_samples)

            # Advance playhead
            self._playhead += chunk_samples
            if self._playhead >= self._total_samples:
                self._playhead %= self._total_samples

            # Re-read controls (may have changed during wait)
            with self._lock:
                ctrl = self._control

            # Apply effects chain
            try:
                # 1. Pitch shift
                if abs(ctrl.pitch_shift) >= 0.05:
                    chunk, _ = self._pitch.process(
                        chunk, ctrl.pitch_shift, self._get_extra_samples
                    )

                # 2. Low-pass filter
                if ctrl.lowpass_cutoff < 0.99:
                    chunk = self._lowpass.process(chunk, ctrl.lowpass_cutoff)

                # 3. Echo
                if ctrl.echo_wet > 0.01:
                    chunk = self._echo.process(chunk, ctrl.echo_wet, ctrl.echo_delay_norm)

                # 4. Reverb
                if ctrl.reverb_freeze:
                    chunk = self._reverb.process(chunk, freeze=True)

                # 5. Volume + mute
                if ctrl.is_muted:
                    chunk = chunk * 0
                else:
                    chunk = chunk * ctrl.volume

                # Clip
                np.clip(chunk, -1.0, 1.0, out=chunk)

            except Exception as e:
                print(f"Effect processing error: {e}")

            # Convert float32 [-1,1] to int16 for pygame
            int_data = (chunk * 32767).astype(np.int16)

            # Create pygame Sound and play
            try:
                sound = pygame.mixer.Sound(buffer=int_data.tobytes())
                channel.play(sound)
            except Exception as e:
                print(f"Playback error: {e}")
                time.sleep(0.1)

        print("Playback loop ended")

    def update_controls(self, state: DJControlState):
        """Thread-safe control update from main thread."""
        with self._lock:
            self._control = state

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
