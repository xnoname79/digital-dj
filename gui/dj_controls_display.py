"""
DJ controls display panel: effect levels, track info, waveform.
"""

import os

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QGroupBox, QProgressBar, QPushButton, QFileDialog,
)
from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QFont

from dj.gesture_interpreter import DJControlState
import dj_config as cfg


class WaveformBar(QWidget):
    """Simple waveform display using a styled QProgressBar approach."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(cfg.DJ_WAVEFORM_HEIGHT)
        self.setStyleSheet("background-color: #1a1a1a; border-radius: 4px;")
        self._position = 0.0  # 0-1

        self._position_label = QLabel("0:00 / 0:00", self)
        self._position_label.setStyleSheet("color: #888; font-size: 11px;")
        self._position_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

    def set_position(self, norm: float, current_sec: float, total_sec: float):
        self._position = norm
        cur_m, cur_s = int(current_sec) // 60, int(current_sec) % 60
        tot_m, tot_s = int(total_sec) // 60, int(total_sec) % 60
        self._position_label.setText(f"{cur_m}:{cur_s:02d} / {tot_m}:{tot_s:02d}")
        self._position_label.setGeometry(0, 0, self.width(), self.height())
        self.update()

    def paintEvent(self, event):
        from PyQt6.QtGui import QPainter, QColor
        super().paintEvent(event)
        painter = QPainter(self)
        w, h = self.width(), self.height()

        # Background
        painter.fillRect(0, 0, w, h, QColor("#1a1a1a"))

        # Waveform placeholder (simple bar showing progress)
        bar_w = int(w * self._position)
        painter.fillRect(0, 0, bar_w, h, QColor(0, 212, 255, 80))

        # Playhead line
        if bar_w > 0:
            painter.setPen(QColor("#00D4FF"))
            painter.drawLine(bar_w, 0, bar_w, h)

        painter.end()


class EffectBar(QWidget):
    """Single effect level indicator."""

    def __init__(self, name: str, color: str = "#00D4FF", parent=None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 2, 0, 2)

        self.name_label = QLabel(name)
        self.name_label.setStyleSheet("color: #aaa; font-size: 12px;")
        self.name_label.setFixedWidth(60)
        layout.addWidget(self.name_label)

        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setValue(0)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(14)
        self.bar.setStyleSheet(f"""
            QProgressBar {{
                background-color: #2a2a2a;
                border: none;
                border-radius: 4px;
            }}
            QProgressBar::chunk {{
                background-color: {color};
                border-radius: 4px;
            }}
        """)
        layout.addWidget(self.bar)

    def set_value(self, value: float):
        """Set value 0.0 - 1.0."""
        self.bar.setValue(int(value * 100))


class DJControlsDisplay(QWidget):
    """Right panel: track info, waveform, effect levels."""

    file_requested = pyqtSignal()  # Emitted when user clicks Load (legacy)
    load_deck_a = pyqtSignal()     # Emitted when user clicks Load Deck A
    load_deck_b = pyqtSignal()     # Emitted when user clicks Load Deck B

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumWidth(280)
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        layout.setSpacing(8)

        # Load buttons
        load_row = QHBoxLayout()

        self.load_btn_a = QPushButton("Load Deck A")
        self.load_btn_a.setStyleSheet(f"""
            QPushButton {{
                background-color: {cfg.DJ_ACCENT_COLOR};
                color: #000;
                font-weight: bold;
                font-size: 13px;
                padding: 10px;
                border-radius: 8px;
            }}
            QPushButton:hover {{
                background-color: #33DDFF;
            }}
        """)
        self.load_btn_a.clicked.connect(self.load_deck_a.emit)
        load_row.addWidget(self.load_btn_a)

        self.load_btn_b = QPushButton("Load Deck B")
        self.load_btn_b.setStyleSheet("""
            QPushButton {
                background-color: #FF9800;
                color: #000;
                font-weight: bold;
                font-size: 13px;
                padding: 10px;
                border-radius: 8px;
            }
            QPushButton:hover {
                background-color: #FFB74D;
            }
        """)
        self.load_btn_b.clicked.connect(self.load_deck_b.emit)
        load_row.addWidget(self.load_btn_b)

        layout.addLayout(load_row)

        # Track info — Deck A
        self.track_label = QLabel("A: No track loaded")
        self.track_label.setFont(QFont("Arial", 12, QFont.Weight.Bold))
        self.track_label.setStyleSheet(f"color: {cfg.DJ_ACCENT_COLOR};")
        self.track_label.setWordWrap(True)
        layout.addWidget(self.track_label)

        # Track info — Deck B
        self.track_label_b = QLabel("B: No track loaded")
        self.track_label_b.setFont(QFont("Arial", 12, QFont.Weight.Bold))
        self.track_label_b.setStyleSheet("color: #FF9800;")
        self.track_label_b.setWordWrap(True)
        layout.addWidget(self.track_label_b)

        self.status_label = QLabel("")
        self.status_label.setStyleSheet("color: #888; font-size: 12px;")
        layout.addWidget(self.status_label)

        # Waveform
        waveform_group = QGroupBox("Waveform")
        waveform_layout = QVBoxLayout(waveform_group)
        self.waveform = WaveformBar()
        waveform_layout.addWidget(self.waveform)
        layout.addWidget(waveform_group)

        # Effect levels
        effects_group = QGroupBox("Effects")
        effects_layout = QVBoxLayout(effects_group)

        self.volume_bar = EffectBar("Volume", "#4CAF50")
        self.filter_bar = EffectBar("LPF", "#FF9800")
        self.hpf_bar = EffectBar("HPF", "#FF5722")
        self.pitch_bar = EffectBar("Pitch", "#E91E63")
        self.echo_bar = EffectBar("Echo", "#9C27B0")
        self.reverb_bar = EffectBar("Reverb", "#2196F3")
        self.crossfade_bar = EffectBar("X-Fade", "#607D8B")

        effects_layout.addWidget(self.volume_bar)
        effects_layout.addWidget(self.filter_bar)
        effects_layout.addWidget(self.hpf_bar)
        effects_layout.addWidget(self.pitch_bar)
        effects_layout.addWidget(self.echo_bar)
        effects_layout.addWidget(self.reverb_bar)
        effects_layout.addWidget(self.crossfade_bar)
        layout.addWidget(effects_group)

        # Gesture guide
        guide_group = QGroupBox("Gesture Guide")
        guide_layout = QVBoxLayout(guide_group)
        guides = [
            ("☝+☝ Index only", "Volume (distance)"),
            ("✌+✌ Peace sign", "Pitch (distance)"),
            ("L Open + Y", "Filter sweep"),
            ("L Idle + X", "Scratch"),
            ("L Fist", "Mute"),
            ("Space", "Play/Pause"),
            ("T", "Tap Tempo (BPM)"),
            ("L", "Loop (set/end/clear)"),
            ("✋+✋ Both open", "Crossfade A↔B"),
            ("1 / 2", "Load Deck A/B"),
            ("R Idle + Y", "HPF (up=cut bass)"),
            ("R Open + Y", "Echo (up=wet, Y=delay)"),
            ("R Pinch 🤏", "Reverb freeze"),
        ]
        for gesture, effect in guides:
            row = QHBoxLayout()
            g_lbl = QLabel(gesture)
            g_lbl.setStyleSheet(f"color: {cfg.DJ_ACCENT_COLOR}; font-size: 11px; font-weight: bold;")
            e_lbl = QLabel(effect)
            e_lbl.setStyleSheet("color: #aaa; font-size: 11px;")
            e_lbl.setAlignment(Qt.AlignmentFlag.AlignRight)
            row.addWidget(g_lbl)
            row.addWidget(e_lbl)
            guide_layout.addLayout(row)

        layout.addWidget(guide_group)
        layout.addStretch()

    def update_controls(self, state: DJControlState):
        """Update all effect displays from current state."""
        self.volume_bar.set_value(0.0 if state.is_muted else state.volume)
        self.filter_bar.set_value(state.lowpass_cutoff)
        self.hpf_bar.set_value(state.highpass_cutoff)
        # Pitch: map -1..+1 to 0..1
        self.pitch_bar.set_value((state.pitch_shift + 1.0) / 2.0)
        self.echo_bar.set_value(state.echo_wet / cfg.DJ_ECHO_MAX_WET if cfg.DJ_ECHO_MAX_WET > 0 else 0)
        self.reverb_bar.set_value(1.0 if state.reverb_freeze else 0.0)
        self.crossfade_bar.set_value(state.crossfade)

        # Status
        parts = []
        if state.is_playing:
            parts.append("Playing")
        else:
            parts.append("Paused")
        if state.is_muted:
            parts.append("MUTED")
        if state.two_hand_mode:
            parts.append("VOL" if state.left_gesture == "volume" else "PITCH")
        if state.bpm > 0:
            parts.append(f"BPM:{state.bpm:.0f}")
        self.status_label.setText(" | ".join(parts))

    def update_waveform(self, position_norm: float, current_sec: float, total_sec: float):
        self.waveform.set_position(position_norm, current_sec, total_sec)

    def set_track_name(self, name: str):
        self.track_label.setText(f"A: {name}")

    def set_track_name_b(self, name: str):
        self.track_label_b.setText(f"B: {name}")
