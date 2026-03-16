"""
Central configuration for hand detection and camera settings.
"""

# ─── Hand Detection ───────────────────────────────────────────────
HAND_MAX_HANDS = 2
HAND_MIN_DETECTION_CONFIDENCE = 0.8
HAND_MIN_TRACKING_CONFIDENCE = 0.5
HAND_MODEL_COMPLEXITY = 1  # 0=lite, 1=full

# ─── Camera ───────────────────────────────────────────────────────
CAMERA_INDEX = 0
CAMERA_WIDTH = 640
CAMERA_HEIGHT = 480
CAMERA_FPS = 30
CAMERA_MIRROR = True  # Flip horizontally for selfie view
