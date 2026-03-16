"""
Main window for DJ Digital app.
Connects camera, hand detection, gesture interpretation, and audio engine.
"""

import time
import os
import numpy as np

from PyQt6.QtWidgets import QMainWindow, QWidget, QHBoxLayout, QVBoxLayout, QLabel, QFileDialog
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QFont, QKeyEvent

from hand_tracking.hand_data import HandData
from dj.gesture_interpreter import GestureInterpreter
from dj.audio_engine import DJAudioEngine
from .dj_camera_widget import DJCameraWidget, DJCameraThread
from .dj_controls_display import DJControlsDisplay
import config
import dj_config as cfg


class DJMainWindow(QMainWindow):
    """Main window for DJ Digital."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle(cfg.DJ_WINDOW_TITLE)
        self.setMinimumSize(cfg.DJ_WINDOW_WIDTH, cfg.DJ_WINDOW_HEIGHT)
        self.setStyleSheet("""
            QMainWindow { background-color: #1e1e1e; }
            QGroupBox {
                color: #ccc;
                border: 1px solid #444;
                border-radius: 6px;
                margin-top: 10px;
                padding-top: 15px;
                font-size: 13px;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 5px;
            }
        """)

        # Core components
        self.gesture_interpreter = GestureInterpreter()
        self.audio_engine = DJAudioEngine(
            sample_rate=cfg.DJ_SAMPLE_RATE,
            buffer_size=cfg.DJ_BUFFER_SIZE,
        )

        # FPS tracking
        self.frame_times: list[float] = []

        # Tap tempo
        self._tap_times: list[float] = []
        # Loop state: 0=none, 1=start set, 2=looping
        self._loop_state: int = 0
        # Active deck for loading
        self._load_deck: str = "a"

        self._setup_ui()
        self._setup_camera()

        # Timer to update waveform position
        self._waveform_timer = QTimer()
        self._waveform_timer.timeout.connect(self._update_waveform)
        self._waveform_timer.start(50)  # 20fps for waveform updates

    def _setup_ui(self):
        central = QWidget()
        self.setCentralWidget(central)

        main_layout = QHBoxLayout(central)
        main_layout.setContentsMargins(10, 10, 10, 10)
        main_layout.setSpacing(10)

        # Left: Camera feed
        camera_layout = QVBoxLayout()

        title = QLabel("DJ Digital")
        title.setFont(QFont("Arial", 20, QFont.Weight.Bold))
        title.setStyleSheet(f"color: {cfg.DJ_ACCENT_COLOR}; padding: 5px;")
        camera_layout.addWidget(title)

        self.camera_widget = DJCameraWidget()
        camera_layout.addWidget(self.camera_widget, stretch=1)

        self.status_label = QLabel("Initializing...")
        self.status_label.setStyleSheet("color: #888; font-size: 13px; padding: 5px;")
        camera_layout.addWidget(self.status_label)

        main_layout.addLayout(camera_layout, stretch=3)

        # Right: Controls display
        right_layout = QVBoxLayout()

        self.controls_display = DJControlsDisplay()
        self.controls_display.file_requested.connect(self._on_load_track)
        right_layout.addWidget(self.controls_display)

        main_layout.addLayout(right_layout, stretch=1)

    def _setup_camera(self):
        self.camera_thread = DJCameraThread(config.CAMERA_INDEX)
        self.camera_thread.frame_ready.connect(self._on_frame)
        self.camera_thread.start()
        self.status_label.setText("Ready! Load a track and use hand gestures to DJ.")

    def _on_load_track(self):
        """Open file dialog to load an audio track."""
        print("Load Track button clicked")
        formats = " ".join(f"*{ext}" for ext in cfg.DJ_SUPPORTED_FORMATS)

        # Try common music directories
        start_dir = "/music"
        if not os.path.isdir(start_dir):
            start_dir = os.path.expanduser("~/Music")
        if not os.path.isdir(start_dir):
            start_dir = "/app"

        path, _ = QFileDialog.getOpenFileName(
            self, "Load Audio Track", start_dir,
            f"Audio Files ({formats});;All Files (*)"
        )
        print(f"Selected file: {path!r}")
        if path:
            deck = self._load_deck
            self.status_label.setText(f"Loading to Deck {deck.upper()}: {path}...")
            success = self.audio_engine.load_file(path, deck=deck)
            if success:
                if deck == "b":
                    self.controls_display.set_track_name_b(self.audio_engine.filename_b)
                else:
                    self.controls_display.set_track_name(self.audio_engine.filename)
                if not self.audio_engine._playing:
                    self.audio_engine.start()
                fn = self.audio_engine.filename_b if deck == "b" else self.audio_engine.filename
                self.status_label.setText(f"Deck {deck.upper()}: {fn}")
                self._load_deck = "a"  # Reset to deck A after loading
            else:
                self.status_label.setText("Failed to load file!")
        else:
            print("No file selected (dialog cancelled)")

    def _on_frame(self, frame: np.ndarray, hands_data: list[HandData]):
        """Process each camera frame."""
        now = time.time()
        self.frame_times.append(now)
        self.frame_times = [t for t in self.frame_times if now - t < 1.0]
        fps = len(self.frame_times)

        # Identify left and right hands (mirror mode)
        # MediaPipe "Left" = user's RIGHT, "Right" = user's LEFT
        left_hand = None
        right_hand = None
        for hand in hands_data:
            if hand.handedness == "Right":  # User's left
                left_hand = hand
            elif hand.handedness == "Left":  # User's right
                right_hand = hand

        # Interpret gestures
        state = self.gesture_interpreter.update(left_hand, right_hand)

        # Update audio engine controls
        self.audio_engine.update_controls(state)

        # Update camera overlay with gesture labels
        self.camera_widget.set_gestures(state.left_gesture, state.right_gesture, state.two_hand_mode)
        self.camera_widget.update_frame(frame, hands_data)

        # Update controls display
        self.controls_display.update_controls(state)

        # Status bar
        parts = [f"FPS: {fps}"]
        if len(hands_data) > 0:
            parts.append(f"Hands: {len(hands_data)}")
        if state.left_gesture != "none":
            parts.append(f"L: {state.left_gesture}")
        if state.right_gesture != "none":
            parts.append(f"R: {state.right_gesture}")
        self.status_label.setText(" | ".join(parts))

    def _update_waveform(self):
        """Periodically update waveform position."""
        if self.audio_engine.is_loaded:
            self.controls_display.update_waveform(
                self.audio_engine.playhead_norm,
                self.audio_engine.position_seconds,
                self.audio_engine.duration_seconds,
            )

    def keyPressEvent(self, event: QKeyEvent):
        """Handle keyboard shortcuts."""
        if event.key() == Qt.Key.Key_Space:
            state = self.gesture_interpreter.state
            state.is_playing = not state.is_playing
            self.audio_engine.update_controls(state)
        elif event.key() == Qt.Key.Key_T:
            self._handle_tap_tempo()
        elif event.key() == Qt.Key.Key_L:
            self._handle_loop()
        elif event.key() == Qt.Key.Key_1:
            self._load_deck = "a"
            self.status_label.setText("Deck A selected — click Load Track")
        elif event.key() == Qt.Key.Key_2:
            self._load_deck = "b"
            self.status_label.setText("Deck B selected — click Load Track")
        else:
            super().keyPressEvent(event)

    def _handle_tap_tempo(self):
        """Record tap and calculate BPM from recent taps."""
        now = time.time()
        # Remove taps older than 3 seconds
        self._tap_times = [t for t in self._tap_times if now - t < 3.0]
        self._tap_times.append(now)

        if len(self._tap_times) >= 3:
            intervals = [
                self._tap_times[i] - self._tap_times[i - 1]
                for i in range(1, len(self._tap_times))
            ]
            avg_interval = sum(intervals) / len(intervals)
            if avg_interval > 0:
                bpm = 60.0 / avg_interval
                bpm = max(60.0, min(200.0, bpm))  # Clamp to reasonable range
                self.gesture_interpreter.state.bpm = bpm
                self.status_label.setText(f"BPM: {bpm:.0f}")

    def _handle_loop(self):
        """Cycle through loop states: none → start set → looping → none."""
        if self._loop_state == 0:
            self.audio_engine.set_loop_start()
            self._loop_state = 1
            self.status_label.setText("Loop: start set (press L again for end)")
        elif self._loop_state == 1:
            self.audio_engine.set_loop_end()
            self._loop_state = 2
            self.status_label.setText("Loop: active (press L to clear)")
        else:
            self.audio_engine.clear_loop()
            self._loop_state = 0
            self.status_label.setText("Loop: cleared")

    def closeEvent(self, event):
        """Clean up on window close."""
        self._waveform_timer.stop()
        self.camera_thread.stop()
        self.audio_engine.shutdown()
        event.accept()
