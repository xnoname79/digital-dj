from dataclasses import dataclass, field
import time


@dataclass
class HandData:
    """Stores hand landmark data from MediaPipe detection."""

    landmarks: list  # List of 21 (x, y, z) tuples (normalized 0-1)
    handedness: str  # "Left" or "Right"
    confidence: float  # Detection confidence score
    timestamp: float = field(default_factory=time.time)

    @property
    def wrist(self) -> tuple:
        return self.landmarks[0]

    @property
    def thumb_tip(self) -> tuple:
        return self.landmarks[4]

    @property
    def index_tip(self) -> tuple:
        return self.landmarks[8]

    @property
    def middle_tip(self) -> tuple:
        return self.landmarks[12]

    @property
    def ring_tip(self) -> tuple:
        return self.landmarks[16]

    @property
    def pinky_tip(self) -> tuple:
        return self.landmarks[20]

    def landmark_pixel(self, idx: int, frame_width: int, frame_height: int) -> tuple:
        """Convert normalized landmark to pixel coordinates."""
        lm = self.landmarks[idx]
        return (int(lm[0] * frame_width), int(lm[1] * frame_height))
