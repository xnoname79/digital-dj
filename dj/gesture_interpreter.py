"""
Interprets hand landmarks into DJ control parameters.

Two-hand controls (when BOTH hands show same pose):
  - Volume: both hands show INDEX ONLY (1 finger up) → distance between 2 index tips
  - Pitch:  both hands show PEACE SIGN (index+middle up) → avg distance of index+middle pairs
  - Other poses with both hands → fall through to single-hand logic

Single-hand controls:
  Left hand:  open+Y → filter cutoff, fist → mute
  Right hand: open+Y → echo wet (up=max) + echo delay, pinch → reverb freeze
  Keyboard:   Space → play/pause

Accuracy improvements:
- Hysteresis on all gesture transitions (different enter/exit thresholds)
- Gesture stability counter (must hold N frames before activating)
- Dead zones for continuous controls
- EMA smoothing for all parameter changes
- Parameter retention: values hold at last position when gesture stops (no decay to default)
"""

from dataclasses import dataclass

import dj_config as cfg
from hand_tracking.hand_data import HandData
from hand_tracking.utils import distance, finger_curl_ratio, thumb_curl_ratio


@dataclass
class DJControlState:
    """Current state of all DJ controls (updated every frame)."""

    # Continuous (0.0 - 1.0 unless noted)
    volume: float = 0.8
    lowpass_cutoff: float = 1.0  # 1.0 = fully open (20kHz)
    highpass_cutoff: float = 0.0  # 0.0 = off (20Hz), 1.0 = 5kHz
    pitch_shift: float = 0.0  # -1.0 to +1.0 → maps to +/- semitones
    echo_wet: float = 0.0
    echo_delay_norm: float = 0.4  # 0-1, maps to DJ_ECHO_MIN_MS..MAX_MS
    reverb_freeze: bool = False
    scratch_speed: float = 0.0  # -1.0 to +1.0 (negative = reverse)
    bpm: float = 0.0  # 0 = manual echo, >0 = beat-synced
    crossfade: float = 0.0  # 0.0 = Deck A, 1.0 = Deck B

    # Discrete triggers
    is_playing: bool = True
    is_muted: bool = False

    # Visual feedback labels
    left_gesture: str = "none"
    right_gesture: str = "none"
    two_hand_mode: bool = False  # True when both hands controlling volume/pitch


def _all_curls(landmarks: list) -> list[float]:
    """Return curl ratios for [index, middle, ring, pinky]."""
    return [
        finger_curl_ratio(landmarks, 8, 5),
        finger_curl_ratio(landmarks, 12, 9),
        finger_curl_ratio(landmarks, 16, 13),
        finger_curl_ratio(landmarks, 20, 17),
    ]


def _is_fist_enter(curls: list[float], thumb_curl: float) -> bool:
    """Check if hand is entering fist state (strict threshold)."""
    return (
        all(c < cfg.DJ_FIST_CURL_THRESHOLD for c in curls)
        and thumb_curl < cfg.DJ_FIST_CURL_THRESHOLD
    )


def _is_fist_hold(curls: list[float], thumb_curl: float) -> bool:
    """Check if hand is still in fist state (relaxed threshold for hysteresis)."""
    return (
        all(c < cfg.DJ_FIST_RELEASE_THRESHOLD for c in curls)
        and thumb_curl < cfg.DJ_FIST_RELEASE_THRESHOLD
    )


def _is_open_enter(curls: list[float]) -> bool:
    """Check if hand is entering open state (strict threshold)."""
    return all(c > cfg.DJ_OPEN_CURL_THRESHOLD for c in curls)


def _is_open_hold(curls: list[float]) -> bool:
    """Check if hand is still in open state (relaxed threshold for hysteresis)."""
    return all(c > cfg.DJ_OPEN_RELEASE_THRESHOLD for c in curls)


def _pinch_distance(landmarks: list) -> float:
    """Distance between thumb tip and index tip."""
    return distance(landmarks[4], landmarks[8])


def _ema(prev: float, new: float, alpha: float = cfg.DJ_SMOOTHING_ALPHA) -> float:
    return alpha * new + (1 - alpha) * prev


def _apply_dead_zone(value: float, dead_zone: float) -> float:
    """Apply dead zone around 0. Values within dead_zone map to 0."""
    if abs(value) < dead_zone:
        return 0.0
    sign = 1.0 if value > 0 else -1.0
    return sign * (abs(value) - dead_zone) / (1.0 - dead_zone)


def _finger_extended_y(
    landmarks: list, tip_idx: int, pip_idx: int, mcp_idx: int
) -> bool:
    """Check if a finger is extended using Y-position: tip above PIP and PIP above MCP.
    In MediaPipe normalized coords, lower Y = higher on screen."""
    return landmarks[tip_idx][1] < landmarks[pip_idx][1] < landmarks[mcp_idx][1]


def _finger_curled_y(landmarks: list, tip_idx: int, pip_idx: int, mcp_idx: int) -> bool:
    """Check if a finger is curled: tip is below or at PIP level."""
    return landmarks[tip_idx][1] >= landmarks[pip_idx][1]


def _is_index_only_y(landmarks: list) -> bool:
    """Index extended, middle+ring+pinky curled — using Y-position comparison."""
    index_up = _finger_extended_y(landmarks, 8, 6, 5)
    middle_down = _finger_curled_y(landmarks, 12, 10, 9)
    ring_down = _finger_curled_y(landmarks, 16, 14, 13)
    pinky_down = _finger_curled_y(landmarks, 20, 18, 17)
    return index_up and middle_down and ring_down and pinky_down


def _is_peace_sign_y(landmarks: list) -> bool:
    """Index+middle extended, ring+pinky curled — using Y-position comparison."""
    index_up = _finger_extended_y(landmarks, 8, 6, 5)
    middle_up = _finger_extended_y(landmarks, 12, 10, 9)
    ring_down = _finger_curled_y(landmarks, 16, 14, 13)
    pinky_down = _finger_curled_y(landmarks, 20, 18, 17)
    return index_up and middle_up and ring_down and pinky_down


def _is_all_extended_y(landmarks: list) -> bool:
    """All four fingers extended — using Y-position comparison."""
    index_up = _finger_extended_y(landmarks, 8, 6, 5)
    middle_up = _finger_extended_y(landmarks, 12, 10, 9)
    ring_up = _finger_extended_y(landmarks, 16, 14, 13)
    pinky_up = _finger_extended_y(landmarks, 20, 18, 17)
    return index_up and middle_up and ring_up and pinky_up


class _GestureTracker:
    """Tracks gesture stability for one hand — requires N consistent frames."""

    def __init__(self):
        self.current_gesture: str = "none"
        self.pending_gesture: str = "none"
        self.pending_count: int = 0

    def propose(self, gesture: str) -> str:
        """Propose a detected gesture. Returns the confirmed gesture."""
        if gesture == self.current_gesture:
            self.pending_gesture = gesture
            self.pending_count = cfg.DJ_GESTURE_STABILITY_FRAMES
            return gesture

        if gesture == self.pending_gesture:
            self.pending_count += 1
            if self.pending_count >= cfg.DJ_GESTURE_STABILITY_FRAMES:
                self.current_gesture = gesture
                return gesture
            return self.current_gesture
        else:
            self.pending_gesture = gesture
            self.pending_count = 1
            return self.current_gesture


class GestureInterpreter:
    """Converts hand landmarks to DJControlState each frame."""

    def __init__(self):
        self.state = DJControlState()
        self._left_tracker = _GestureTracker()
        self._right_tracker = _GestureTracker()
        self._left_prev_gesture = "none"
        self._right_prev_gesture = "none"
        self._two_hand_pose = "none"  # "volume", "pitch", or "none"
        self._left_prev_wrist_x: float = 0.5  # For scratch velocity tracking

    def update(
        self, left_hand: HandData | None, right_hand: HandData | None
    ) -> DJControlState:
        """Process current frame hands and return updated control state.

        Key behavior: effect parameters (volume, pitch, filter, echo) are HELD
        at their last value when the controlling gesture stops. They only change
        when actively controlled by a gesture.
        """
        left_ok = (
            left_hand is not None and left_hand.confidence > cfg.DJ_CONFIDENCE_THRESHOLD
        )
        right_ok = (
            right_hand is not None
            and right_hand.confidence > cfg.DJ_CONFIDENCE_THRESHOLD
        )

        # Two-hand mode: both hands visible AND matching pose → volume or pitch
        two_hand_handled = False
        if left_ok and right_ok:
            two_hand_handled = self._try_two_hands(left_hand, right_hand)

        if two_hand_handled:
            return self.state

        # Not in two-hand mode
        self.state.two_hand_mode = False

        if left_ok:
            self._process_left(left_hand)
        else:
            confirmed = self._left_tracker.propose("none")
            if confirmed == "none":
                self.state.is_muted = False
                self.state.left_gesture = "none"
                self._left_prev_gesture = "none"
                # Do NOT reset lowpass_cutoff — hold last value

        if right_ok:
            self._process_right(right_hand)
        else:
            confirmed = self._right_tracker.propose("none")
            if confirmed == "none":
                self.state.reverb_freeze = False
                self.state.right_gesture = "none"
                self._right_prev_gesture = "none"
                # Do NOT reset pitch_shift or echo_wet — hold last values

        return self.state

    def _try_two_hands(self, left_hand: HandData, right_hand: HandData) -> bool:
        """Try to detect two-hand poses. Returns True if a two-hand control was activated.

        Uses Y-position comparison (tip vs PIP vs MCP) for robust finger detection.
        No stability delay — Y-position is already very stable frame-to-frame.
        """
        lm_l = left_hand.landmarks
        lm_r = right_hand.landmarks

        # Detect pose using Y-position (much more reliable than curl ratio)
        detected = "none"

        if _is_index_only_y(lm_l) and _is_index_only_y(lm_r):
            detected = "volume"
        elif _is_peace_sign_y(lm_l) and _is_peace_sign_y(lm_r):
            detected = "pitch"
        elif _is_all_extended_y(lm_l) and _is_all_extended_y(lm_r):
            detected = "crossfade"

        self._two_hand_pose = detected

        if detected == "volume":
            index_dist = distance(lm_l[8], lm_r[8])
            vol_range = cfg.DJ_VOLUME_MAX_DIST - cfg.DJ_VOLUME_MIN_DIST
            if vol_range > 0:
                vol_raw = (index_dist - cfg.DJ_VOLUME_MIN_DIST) / vol_range
            else:
                vol_raw = 0.5
            vol_raw = max(0.0, min(1.0, vol_raw))
            self.state.volume = _ema(
                self.state.volume, vol_raw, cfg.DJ_TWO_HAND_SMOOTHING_ALPHA
            )

            self.state.is_muted = False
            self.state.two_hand_mode = True
            self.state.left_gesture = "volume"
            self.state.right_gesture = "volume"
            self._left_prev_gesture = "volume"
            self._right_prev_gesture = "volume"
            return True

        if detected == "pitch":
            index_dist = distance(lm_l[8], lm_r[8])
            middle_dist = distance(lm_l[12], lm_r[12])
            avg_dist = (index_dist + middle_dist) / 2.0
            pitch_range = cfg.DJ_PITCH_MAX_DIST - cfg.DJ_PITCH_MIN_DIST
            if pitch_range > 0:
                pitch_raw = (avg_dist - cfg.DJ_PITCH_MIN_DIST) / pitch_range
            else:
                pitch_raw = 0.5
            # Map 0..1 → -1..+1
            pitch_raw = pitch_raw * 2.0 - 1.0
            pitch_raw = max(-1.0, min(1.0, pitch_raw))
            pitch_raw = _apply_dead_zone(pitch_raw, cfg.DJ_PITCH_DEAD_ZONE)
            self.state.pitch_shift = _ema(
                self.state.pitch_shift, pitch_raw, cfg.DJ_TWO_HAND_SMOOTHING_ALPHA
            )

            self.state.two_hand_mode = True
            self.state.left_gesture = "pitch"
            self.state.right_gesture = "pitch"
            self._left_prev_gesture = "pitch"
            self._right_prev_gesture = "pitch"
            return True

        if detected == "crossfade":
            # Distance between wrists controls crossfade position
            wrist_dist = distance(lm_l[0], lm_r[0])
            cf_range = cfg.DJ_CROSSFADE_MAX_DIST - cfg.DJ_CROSSFADE_MIN_DIST
            if cf_range > 0:
                cf_raw = (wrist_dist - cfg.DJ_CROSSFADE_MIN_DIST) / cf_range
            else:
                cf_raw = 0.5
            cf_raw = max(0.0, min(1.0, cf_raw))
            self.state.crossfade = _ema(
                self.state.crossfade, cf_raw, cfg.DJ_CROSSFADE_SMOOTHING_ALPHA
            )

            self.state.two_hand_mode = True
            self.state.left_gesture = "crossfade"
            self.state.right_gesture = "crossfade"
            self._left_prev_gesture = "crossfade"
            self._right_prev_gesture = "crossfade"
            return True

        # Poses don't match a two-hand control → fall through to single-hand
        return False

    def _classify_left(
        self, curls: list[float], thumb_curl: float, pinch_dist: float
    ) -> str:
        """Classify left hand gesture with hysteresis."""
        prev = self._left_prev_gesture

        if prev == "fist" and _is_fist_hold(curls, thumb_curl):
            return "fist"
        if prev == "open" and _is_open_hold(curls):
            return "open"

        if _is_fist_enter(curls, thumb_curl):
            return "fist"
        if _is_open_enter(curls):
            return "open"

        return "idle"

    def _classify_right(
        self, curls: list[float], thumb_curl: float, pinch_dist: float
    ) -> str:
        """Classify right hand gesture with hysteresis."""
        prev = self._right_prev_gesture

        # Pinch hold (hysteresis — relaxed threshold to keep holding)
        # if prev == "pinch" and pinch_dist < cfg.DJ_PINCH_RELEASE_THRESHOLD:
        #     return "pinch"
        if prev == "open" and _is_open_hold(curls):
            return "open"

        # Pinch enter (strict threshold)
        # if pinch_dist < cfg.DJ_PINCH_THRESHOLD:
        #     return "pinch"
        if _is_open_enter(curls):
            return "open"

        return "idle"

    def _process_left(self, hand: HandData):
        lm = hand.landmarks
        curls = _all_curls(lm)
        thumb_curl = thumb_curl_ratio(lm)
        pinch_dist = _pinch_distance(lm)

        raw_gesture = self._classify_left(curls, thumb_curl, pinch_dist)
        gesture = self._left_tracker.propose(raw_gesture)
        self._left_prev_gesture = gesture

        if gesture == "fist":
            self.state.is_muted = True
            self.state.left_gesture = "fist"

        elif gesture == "open":
            wrist_y = lm[0][1]  # 0=top, 1=bottom
            cutoff = 1.0 - wrist_y  # top=open, bottom=closed
            cutoff = max(0.0, min(1.0, cutoff))
            self.state.lowpass_cutoff = _ema(self.state.lowpass_cutoff, cutoff)
            self.state.is_muted = False
            self.state.left_gesture = "open"

        else:
            self.state.is_muted = False
            self.state.left_gesture = "idle"
            # Scratch: track wrist X velocity
            wrist_x = lm[0][0]
            velocity = (wrist_x - self._left_prev_wrist_x) * cfg.DJ_SCRATCH_SENSITIVITY
            velocity = max(-1.0, min(1.0, velocity))
            self.state.scratch_speed = _ema(self.state.scratch_speed, velocity)
            self._left_prev_wrist_x = wrist_x

    def _process_right(self, hand: HandData):
        lm = hand.landmarks
        curls = _all_curls(lm)
        thumb_curl = thumb_curl_ratio(lm)
        pinch_dist = _pinch_distance(lm)

        raw_gesture = self._classify_right(curls, thumb_curl, pinch_dist)
        gesture = self._right_tracker.propose(raw_gesture)
        self._right_prev_gesture = gesture

        if gesture == "pinch":
            self.state.reverb_freeze = True
            # self.state.right_gesture = "pinch"

        elif gesture == "open":
            wrist_y = lm[0][1]
            # Echo wet: top=max, bottom=0 (same axis as filter cutoff)
            echo_wet = (1.0 - max(0.0, min(1.0, wrist_y))) * cfg.DJ_ECHO_MAX_WET
            echo_delay = max(0.0, min(1.0, wrist_y))
            self.state.echo_wet = _ema(self.state.echo_wet, echo_wet)
            self.state.echo_delay_norm = _ema(self.state.echo_delay_norm, echo_delay)
            self.state.reverb_freeze = False
            self.state.right_gesture = "open"

        else:
            self.state.reverb_freeze = False
            self.state.right_gesture = "idle"
            # HPF control: hand high = cut bass, hand low = off
            wrist_y = lm[0][1]
            hpf = 1.0 - max(
                0.0, min(1.0, wrist_y)
            )  # top=1.0 (cut bass), bottom=0.0 (off)
            self.state.highpass_cutoff = _ema(self.state.highpass_cutoff, hpf)
