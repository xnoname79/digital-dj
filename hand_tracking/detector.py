import cv2
import numpy as np
import mediapipe as mp
import time
import os

from .hand_data import HandData

# MediaPipe tasks API (>= 0.10.14)
BaseOptions = mp.tasks.BaseOptions
HandLandmarker = mp.tasks.vision.HandLandmarker
HandLandmarkerOptions = mp.tasks.vision.HandLandmarkerOptions
RunningMode = mp.tasks.vision.RunningMode

# Default model path
DEFAULT_MODEL_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "assets", "models", "hand_landmarker.task"
)

# Hand landmark connections for drawing
HAND_CONNECTIONS = [
    (0, 1), (1, 2), (2, 3), (3, 4),        # thumb
    (0, 5), (5, 6), (6, 7), (7, 8),         # index
    (0, 9), (9, 10), (10, 11), (11, 12),    # middle
    (0, 13), (13, 14), (14, 15), (15, 16),  # ring
    (0, 17), (17, 18), (18, 19), (19, 20),  # pinky
    (5, 9), (9, 13), (13, 17),              # palm
]


class HandDetector:
    """Wraps MediaPipe HandLandmarker for detecting and tracking hands."""

    def __init__(self, max_hands: int = 2, min_detection_confidence: float = 0.7,
                 min_tracking_confidence: float = 0.5, model_complexity: int = 0,
                 model_path: str | None = None):
        if model_path is None:
            model_path = DEFAULT_MODEL_PATH

        options = HandLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=model_path),
            running_mode=RunningMode.VIDEO,
            num_hands=max_hands,
            min_hand_detection_confidence=min_detection_confidence,
            min_hand_presence_confidence=min_detection_confidence,
            min_tracking_confidence=min_tracking_confidence,
        )
        self.landmarker = HandLandmarker.create_from_options(options)
        self._frame_timestamp_ms = 0

    def detect(self, frame) -> list[HandData]:
        """
        Process a BGR frame and return list of HandData.
        The frame should be mirrored (selfie view) for correct L/R classification.
        """
        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb_frame)

        # Timestamp must be monotonically increasing for VIDEO mode
        self._frame_timestamp_ms += 33  # ~30fps
        result = self.landmarker.detect_for_video(mp_image, self._frame_timestamp_ms)

        hands_data = []
        timestamp = time.time()

        if result.hand_landmarks and result.handedness:
            for hand_landmarks, handedness_list in zip(
                result.hand_landmarks, result.handedness
            ):
                landmarks = [
                    (lm.x, lm.y, lm.z) for lm in hand_landmarks
                ]
                label = handedness_list[0].category_name  # "Left" or "Right"
                confidence = handedness_list[0].score

                hands_data.append(HandData(
                    landmarks=landmarks,
                    handedness=label,
                    confidence=confidence,
                    timestamp=timestamp,
                ))

        return hands_data

    def draw_landmarks(self, frame, hands_data: list[HandData]):
        """Draw hand landmarks and connections on the frame."""
        h, w = frame.shape[:2]

        for hand in hands_data:
            color = (0, 255, 0) if hand.handedness == "Left" else (0, 150, 255)
            label_color = (0, 200, 0) if hand.handedness == "Left" else (0, 120, 255)

            for start, end in HAND_CONNECTIONS:
                p1 = hand.landmark_pixel(start, w, h)
                p2 = hand.landmark_pixel(end, w, h)
                cv2.line(frame, p1, p2, color, 2)

            for i in range(21):
                px, py = hand.landmark_pixel(i, w, h)
                radius = 5 if i in (4, 8, 12, 16, 20) else 3
                cv2.circle(frame, (px, py), radius, color, -1)

            wrist = hand.landmark_pixel(0, w, h)
            label = f"{'L' if hand.handedness == 'Left' else 'R'} ({hand.confidence:.0%})"
            cv2.putText(frame, label, (wrist[0] - 20, wrist[1] + 30),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.6, label_color, 2)

        return frame

    def release(self):
        self.landmarker.close()
