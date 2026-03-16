"""
Camera widget for DJ Digital.
Captures camera frames, runs hand detection, draws gesture overlay.
"""

import cv2
import numpy as np

from PyQt6.QtWidgets import QLabel
from PyQt6.QtCore import QThread, pyqtSignal, Qt
from PyQt6.QtGui import QImage, QPixmap

from hand_tracking.detector import HandDetector
from hand_tracking.hand_data import HandData
import config
import dj_config as dj_cfg


class DJCameraThread(QThread):
    """Background thread for camera capture and hand detection."""

    frame_ready = pyqtSignal(np.ndarray, list)  # frame, list[HandData]

    def __init__(self, camera_index: int = 0):
        super().__init__()
        self.camera_index = camera_index
        self.running = False
        self.detector = HandDetector(
            max_hands=config.HAND_MAX_HANDS,
            min_detection_confidence=config.HAND_MIN_DETECTION_CONFIDENCE,
            min_tracking_confidence=config.HAND_MIN_TRACKING_CONFIDENCE,
            model_complexity=config.HAND_MODEL_COMPLEXITY,
        )

    def run(self):
        cap = cv2.VideoCapture(self.camera_index)
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, config.CAMERA_WIDTH)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, config.CAMERA_HEIGHT)
        cap.set(cv2.CAP_PROP_FPS, config.CAMERA_FPS)

        self.running = True

        while self.running:
            ret, frame = cap.read()
            if not ret:
                continue

            if config.CAMERA_MIRROR:
                frame = cv2.flip(frame, 1)

            hands_data = self.detector.detect(frame)

            # Draw full hand landmarks for DJ (more visual feedback)
            self.detector.draw_landmarks(frame, hands_data)

            self.frame_ready.emit(frame, hands_data)

        cap.release()
        self.detector.release()

    def stop(self):
        self.running = False
        self.wait()


class DJCameraWidget(QLabel):
    """Displays camera feed with gesture labels overlay."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(640, 480)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setStyleSheet("background-color: #1a1a1a; border-radius: 8px;")
        self.setText("Starting camera...")

        self._left_gesture = "none"
        self._right_gesture = "none"
        self._two_hand_mode = False

    def set_gestures(self, left: str, right: str, two_hand_mode: bool = False):
        """Update gesture labels for overlay."""
        self._left_gesture = left
        self._right_gesture = right
        self._two_hand_mode = two_hand_mode

    def update_frame(self, frame: np.ndarray, hands_data: list[HandData]):
        """Draw gesture info and display frame."""
        h, w = frame.shape[:2]

        # Collect hands by side for two-hand drawing
        left_hand_data = None  # user's left = MediaPipe "Right"
        right_hand_data = None  # user's right = MediaPipe "Left"

        # Draw gesture labels near each hand
        for hand in hands_data:
            wrist_x, wrist_y = hand.landmark_pixel(0, w, h)

            # Mirror: MediaPipe "Left" = user's right, "Right" = user's left
            if hand.handedness == "Left":
                gesture = self._right_gesture
                label = f"R: {gesture}"
                color = (255, 180, 0)  # Cyan-ish in BGR
                right_hand_data = hand
            else:
                gesture = self._left_gesture
                label = f"L: {gesture}"
                color = (0, 255, 200)  # Green-ish
                left_hand_data = hand

            # Draw label above wrist
            cv2.putText(frame, label, (wrist_x - 30, wrist_y - 20),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2)

        # Two-hand mode: draw lines between corresponding fingers
        if self._two_hand_mode and left_hand_data and right_hand_data:
            gesture = self._left_gesture  # both sides have same label in two-hand

            if gesture == "volume":
                # Index fingers — green line
                l_idx = left_hand_data.landmark_pixel(8, w, h)
                r_idx = right_hand_data.landmark_pixel(8, w, h)
                cv2.line(frame, l_idx, r_idx, (0, 255, 100), 3)
                mid_x = (l_idx[0] + r_idx[0]) // 2
                mid_y = (l_idx[1] + r_idx[1]) // 2
                cv2.putText(frame, "VOL", (mid_x - 15, mid_y - 10),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 100), 2)

            elif gesture == "pitch":
                # Index fingers — magenta line
                l_idx = left_hand_data.landmark_pixel(8, w, h)
                r_idx = right_hand_data.landmark_pixel(8, w, h)
                cv2.line(frame, l_idx, r_idx, (255, 0, 200), 2)
                # Middle fingers — magenta line
                l_mid = left_hand_data.landmark_pixel(12, w, h)
                r_mid = right_hand_data.landmark_pixel(12, w, h)
                cv2.line(frame, l_mid, r_mid, (255, 0, 200), 2)
                mid_x = (l_idx[0] + r_idx[0] + l_mid[0] + r_mid[0]) // 4
                mid_y = (l_idx[1] + r_idx[1] + l_mid[1] + r_mid[1]) // 4
                cv2.putText(frame, "PITCH", (mid_x - 20, mid_y - 10),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 0, 200), 2)

            elif gesture == "crossfade":
                # Wrists — orange line
                l_w = left_hand_data.landmark_pixel(0, w, h)
                r_w = right_hand_data.landmark_pixel(0, w, h)
                cv2.line(frame, l_w, r_w, (0, 165, 255), 3)
                mid_x = (l_w[0] + r_w[0]) // 2
                mid_y = (l_w[1] + r_w[1]) // 2
                cv2.putText(frame, "X-FADE", (mid_x - 25, mid_y - 10),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 165, 255), 2)

        # Debug: show finger up/down status for each hand
        if dj_cfg.DJ_DEBUG_CURLS:
            for hand in hands_data:
                lm = hand.landmarks
                # Check each finger: tip above PIP = up, else down
                fingers = [
                    ("I", lm[8][1] < lm[6][1]),   # index: tip 8 vs PIP 6
                    ("M", lm[12][1] < lm[10][1]),  # middle: tip 12 vs PIP 10
                    ("R", lm[16][1] < lm[14][1]),  # ring: tip 16 vs PIP 14
                    ("P", lm[20][1] < lm[18][1]),  # pinky: tip 20 vs PIP 18
                ]
                wrist_px, wrist_py = hand.landmark_pixel(0, w, h)
                parts = []
                for lbl, is_up in fingers:
                    arrow = "^" if is_up else "v"
                    parts.append(f"{lbl}{arrow}")
                txt = " ".join(parts)
                color = (0, 255, 100) if fingers[0][1] else (100, 100, 255)
                cv2.putText(frame, txt, (wrist_px - 50, wrist_py + 40),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.45, color, 1)

        # Draw DJ overlay info at top
        if self._two_hand_mode:
            modes = {"volume": "VOLUME", "pitch": "PITCH", "crossfade": "CROSSFADE"}
            mode_text = modes.get(self._left_gesture, "TWO-HAND")
        else:
            mode_text = "Gesture Control"
        overlay_text = f"DJ Digital - {mode_text}"
        cv2.putText(frame, overlay_text, (10, 25),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 212, 255), 2)

        # Convert to QPixmap and display
        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        h, w, ch = rgb_frame.shape
        bytes_per_line = ch * w
        qt_image = QImage(rgb_frame.data, w, h, bytes_per_line, QImage.Format.Format_RGB888)
        pixmap = QPixmap.fromImage(qt_image)

        scaled = pixmap.scaled(
            self.size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self.setPixmap(scaled)
