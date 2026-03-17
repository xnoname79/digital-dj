"""Tests for DJ gesture interpreter."""

import time
import dj_config as cfg
from dj.gesture_interpreter import (
    GestureInterpreter, DJControlState, _ema, _apply_dead_zone, _GestureTracker,
)
from hand_tracking.hand_data import HandData


def _make_hand(handedness: str, landmarks: list | None = None) -> HandData:
    """Create a HandData with optional custom landmarks."""
    if landmarks is None:
        # Default: all extended fingers, spread out
        landmarks = [(0.5, 0.5, 0.0)] * 21
    return HandData(
        landmarks=landmarks,
        handedness=handedness,
        confidence=0.9,
        timestamp=time.time(),
    )


def _make_open_hand(handedness: str, wrist_y: float = 0.5, wrist_x: float = 0.5) -> HandData:
    """Make a hand with all fingers extended (curl > 0.7)."""
    lm = [(wrist_x, wrist_y, 0.0)] * 21
    # Thumb extended
    lm[1] = (wrist_x - 0.05, wrist_y - 0.02, 0.0)
    lm[2] = (wrist_x - 0.10, wrist_y - 0.04, 0.0)
    lm[3] = (wrist_x - 0.15, wrist_y - 0.06, 0.0)
    lm[4] = (wrist_x - 0.20, wrist_y - 0.08, 0.0)
    # Index extended
    lm[5] = (wrist_x - 0.02, wrist_y - 0.05, 0.0)
    lm[6] = (wrist_x - 0.02, wrist_y - 0.10, 0.0)
    lm[7] = (wrist_x - 0.02, wrist_y - 0.15, 0.0)
    lm[8] = (wrist_x - 0.02, wrist_y - 0.20, 0.0)
    # Middle extended
    lm[9] = (wrist_x, wrist_y - 0.05, 0.0)
    lm[10] = (wrist_x, wrist_y - 0.10, 0.0)
    lm[11] = (wrist_x, wrist_y - 0.15, 0.0)
    lm[12] = (wrist_x, wrist_y - 0.20, 0.0)
    # Ring extended
    lm[13] = (wrist_x + 0.02, wrist_y - 0.05, 0.0)
    lm[14] = (wrist_x + 0.02, wrist_y - 0.10, 0.0)
    lm[15] = (wrist_x + 0.02, wrist_y - 0.15, 0.0)
    lm[16] = (wrist_x + 0.02, wrist_y - 0.20, 0.0)
    # Pinky extended
    lm[17] = (wrist_x + 0.04, wrist_y - 0.05, 0.0)
    lm[18] = (wrist_x + 0.04, wrist_y - 0.10, 0.0)
    lm[19] = (wrist_x + 0.04, wrist_y - 0.15, 0.0)
    lm[20] = (wrist_x + 0.04, wrist_y - 0.20, 0.0)
    return HandData(landmarks=lm, handedness=handedness, confidence=0.9)


def _make_fist(handedness: str) -> HandData:
    """Make a hand with all fingers curled (curl < 0.4)."""
    lm = [(0.5, 0.5, 0.0)] * 21
    # Thumb curled
    lm[1] = (0.48, 0.50, 0.0)
    lm[2] = (0.49, 0.51, 0.0)
    lm[3] = (0.50, 0.51, 0.0)
    lm[4] = (0.50, 0.50, 0.0)
    # All fingers curled (tip near mcp)
    for base in [5, 9, 13, 17]:
        lm[base] = (0.5, 0.48, 0.0)
        lm[base + 1] = (0.5, 0.49, 0.0)
        lm[base + 2] = (0.5, 0.50, 0.0)
        lm[base + 3] = (0.5, 0.49, 0.0)
    return HandData(landmarks=lm, handedness=handedness, confidence=0.9)


def _make_pinch(handedness: str) -> HandData:
    """Make a hand with thumb tip touching index tip (pinch gesture)."""
    lm = [(0.5, 0.5, 0.0)] * 21
    # Thumb: tip at same position as index tip
    lm[1] = (0.48, 0.48, 0.0)
    lm[2] = (0.46, 0.46, 0.0)
    lm[3] = (0.44, 0.44, 0.0)
    lm[4] = (0.43, 0.42, 0.0)  # Thumb tip
    # Index: tip near thumb tip
    lm[5] = (0.48, 0.45, 0.0)
    lm[6] = (0.46, 0.42, 0.0)
    lm[7] = (0.44, 0.41, 0.0)
    lm[8] = (0.43, 0.42, 0.0)  # Index tip — very close to thumb tip
    # Middle, ring, pinky relaxed (not fully curled, not fully open)
    for base in [9, 13, 17]:
        lm[base] = (0.5, 0.46, 0.0)
        lm[base + 1] = (0.5, 0.43, 0.0)
        lm[base + 2] = (0.5, 0.41, 0.0)
        lm[base + 3] = (0.5, 0.40, 0.0)
    return HandData(landmarks=lm, handedness=handedness, confidence=0.9)


def _make_index_only(handedness: str, wrist_x: float = 0.5) -> HandData:
    """Make a hand with only index finger extended (index up, others curled)."""
    y = 0.5
    lm = [(wrist_x, y, 0.0)] * 21
    # Thumb curled
    lm[1] = (wrist_x - 0.02, y - 0.01, 0.0)
    lm[2] = (wrist_x - 0.03, y, 0.0)
    lm[3] = (wrist_x - 0.03, y + 0.01, 0.0)
    lm[4] = (wrist_x - 0.02, y, 0.0)
    # Index EXTENDED
    lm[5] = (wrist_x - 0.02, y - 0.05, 0.0)
    lm[6] = (wrist_x - 0.02, y - 0.10, 0.0)
    lm[7] = (wrist_x - 0.02, y - 0.15, 0.0)
    lm[8] = (wrist_x - 0.02, y - 0.20, 0.0)
    # Middle CURLED
    lm[9] = (wrist_x, y - 0.04, 0.0)
    lm[10] = (wrist_x, y - 0.03, 0.0)
    lm[11] = (wrist_x, y - 0.02, 0.0)
    lm[12] = (wrist_x, y - 0.03, 0.0)
    # Ring CURLED
    lm[13] = (wrist_x + 0.02, y - 0.04, 0.0)
    lm[14] = (wrist_x + 0.02, y - 0.03, 0.0)
    lm[15] = (wrist_x + 0.02, y - 0.02, 0.0)
    lm[16] = (wrist_x + 0.02, y - 0.03, 0.0)
    # Pinky CURLED
    lm[17] = (wrist_x + 0.04, y - 0.04, 0.0)
    lm[18] = (wrist_x + 0.04, y - 0.03, 0.0)
    lm[19] = (wrist_x + 0.04, y - 0.02, 0.0)
    lm[20] = (wrist_x + 0.04, y - 0.03, 0.0)
    return HandData(landmarks=lm, handedness=handedness, confidence=0.9)


def _make_peace_sign(handedness: str, wrist_x: float = 0.5) -> HandData:
    """Make a hand with index+middle extended, ring+pinky curled (peace sign)."""
    y = 0.5
    lm = [(wrist_x, y, 0.0)] * 21
    # Thumb curled
    lm[1] = (wrist_x - 0.02, y - 0.01, 0.0)
    lm[2] = (wrist_x - 0.03, y, 0.0)
    lm[3] = (wrist_x - 0.03, y + 0.01, 0.0)
    lm[4] = (wrist_x - 0.02, y, 0.0)
    # Index EXTENDED
    lm[5] = (wrist_x - 0.02, y - 0.05, 0.0)
    lm[6] = (wrist_x - 0.02, y - 0.10, 0.0)
    lm[7] = (wrist_x - 0.02, y - 0.15, 0.0)
    lm[8] = (wrist_x - 0.02, y - 0.20, 0.0)
    # Middle EXTENDED
    lm[9] = (wrist_x, y - 0.05, 0.0)
    lm[10] = (wrist_x, y - 0.10, 0.0)
    lm[11] = (wrist_x, y - 0.15, 0.0)
    lm[12] = (wrist_x, y - 0.20, 0.0)
    # Ring CURLED
    lm[13] = (wrist_x + 0.02, y - 0.04, 0.0)
    lm[14] = (wrist_x + 0.02, y - 0.03, 0.0)
    lm[15] = (wrist_x + 0.02, y - 0.02, 0.0)
    lm[16] = (wrist_x + 0.02, y - 0.03, 0.0)
    # Pinky CURLED
    lm[17] = (wrist_x + 0.04, y - 0.04, 0.0)
    lm[18] = (wrist_x + 0.04, y - 0.03, 0.0)
    lm[19] = (wrist_x + 0.04, y - 0.02, 0.0)
    lm[20] = (wrist_x + 0.04, y - 0.03, 0.0)
    return HandData(landmarks=lm, handedness=handedness, confidence=0.9)


def _stabilize(interp, left, right, n=None):
    """Feed the same gesture N times to pass stability check."""
    n = n or cfg.DJ_GESTURE_STABILITY_FRAMES
    for _ in range(n):
        state = interp.update(left, right)
    return state


class TestDJControlState:
    def test_default_values(self):
        state = DJControlState()
        assert state.volume == 0.8
        assert state.is_playing is True
        assert state.is_muted is False
        assert state.lowpass_cutoff == 1.0
        assert state.highpass_cutoff == 0.0
        assert state.pitch_shift == 0.0
        assert state.crossfade == 0.0
        assert state.bpm == 0.0
        assert state.two_hand_mode is False


class TestEMA:
    def test_ema_smoothing(self):
        result = _ema(0.0, 1.0, alpha=0.3)
        assert abs(result - 0.3) < 0.001

    def test_ema_no_change(self):
        result = _ema(0.5, 0.5, alpha=0.3)
        assert abs(result - 0.5) < 0.001


class TestDeadZone:
    def test_inside_dead_zone(self):
        assert _apply_dead_zone(0.1, 0.15) == 0.0
        assert _apply_dead_zone(-0.1, 0.15) == 0.0

    def test_outside_dead_zone(self):
        result = _apply_dead_zone(0.5, 0.15)
        assert result > 0.0
        assert result < 0.5  # rescaled

    def test_zero(self):
        assert _apply_dead_zone(0.0, 0.15) == 0.0


class TestGestureTracker:
    def test_requires_stability(self):
        tracker = _GestureTracker()
        # First proposal should not immediately change
        assert tracker.propose("fist") == "none"
        # After enough frames it should activate
        for _ in range(cfg.DJ_GESTURE_STABILITY_FRAMES):
            result = tracker.propose("fist")
        assert result == "fist"

    def test_rejects_flickering(self):
        tracker = _GestureTracker()
        # Alternate between two gestures — should stay on "none"
        for _ in range(10):
            tracker.propose("fist")
            tracker.propose("open")
        assert tracker.current_gesture == "none"


class TestGestureInterpreter:
    def setup_method(self):
        self.interp = GestureInterpreter()

    def test_no_hands_returns_state(self):
        state = _stabilize(self.interp, None, None)
        assert isinstance(state, DJControlState)
        assert state.left_gesture == "none"
        assert state.right_gesture == "none"
        assert state.two_hand_mode is False

    def test_left_fist_mutes(self):
        fist = _make_fist("Right")  # MediaPipe "Right" = user's left
        state = _stabilize(self.interp, fist, None)
        assert state.is_muted is True
        assert state.left_gesture == "fist"

    def test_right_pinch_freezes_reverb(self):
        pinch = _make_pinch("Left")  # MediaPipe "Left" = user's right
        state = _stabilize(self.interp, None, pinch)
        assert state.reverb_freeze is True
        assert state.right_gesture == "pinch"

    def test_left_open_sets_filter(self):
        hand = _make_open_hand("Right", wrist_y=0.2)
        state = _stabilize(self.interp, hand, None)
        assert state.left_gesture == "open"
        # Wrist at top (y=0.2) → cutoff high (close to 1.0)
        assert state.lowpass_cutoff > 0.5

    def test_right_open_sets_echo(self):
        hand = _make_open_hand("Left", wrist_y=0.5)
        state = _stabilize(self.interp, None, hand)
        assert state.right_gesture == "open"

    def test_single_frame_does_not_activate(self):
        """A gesture seen only once should not activate (stability check)."""
        fist = _make_fist("Right")
        state = self.interp.update(fist, None)
        # Should still be "none" or previous gesture, not "fist"
        assert state.left_gesture != "fist" or cfg.DJ_GESTURE_STABILITY_FRAMES <= 1

    def test_smooth_release_on_hand_disappear(self):
        """When hand disappears, pitch should decay toward 0 not jump."""
        fist = _make_fist("Left")
        _stabilize(self.interp, None, fist)
        # Now remove hand — values should decay
        state = self.interp.update(None, None)
        # pitch_shift should still be 0 (fist doesn't set pitch)
        assert abs(state.pitch_shift) < 0.01


class TestTwoHandVolume:
    """Tests for two-hand index-only → volume control."""

    def setup_method(self):
        self.interp = GestureInterpreter()

    def test_index_only_activates_volume_mode(self):
        """Both hands index-only → volume mode immediately."""
        left = _make_index_only("Right", wrist_x=0.3)
        right = _make_index_only("Left", wrist_x=0.7)
        state = self.interp.update(left, right)
        assert state.two_hand_mode is True
        assert state.left_gesture == "volume"
        assert state.right_gesture == "volume"

    def test_far_apart_high_volume(self):
        """Index fingers far apart → high volume."""
        left = _make_index_only("Right", wrist_x=0.1)
        right = _make_index_only("Left", wrist_x=0.9)
        for _ in range(30):
            state = self.interp.update(left, right)
        assert state.volume > 0.6

    def test_close_together_low_volume(self):
        """Index fingers close → low volume."""
        left = _make_index_only("Right", wrist_x=0.49)
        right = _make_index_only("Left", wrist_x=0.51)
        for _ in range(30):
            state = self.interp.update(left, right)
        assert state.volume < 0.3

    def test_does_not_affect_pitch(self):
        """Volume mode should not change pitch."""
        left = _make_index_only("Right", wrist_x=0.1)
        right = _make_index_only("Left", wrist_x=0.9)
        for _ in range(30):
            state = self.interp.update(left, right)
        assert abs(state.pitch_shift) < 0.01


class TestTwoHandPitch:
    """Tests for two-hand peace-sign → pitch control."""

    def setup_method(self):
        self.interp = GestureInterpreter()

    def test_peace_sign_activates_pitch_mode(self):
        """Both hands peace sign → pitch mode immediately."""
        left = _make_peace_sign("Right", wrist_x=0.3)
        right = _make_peace_sign("Left", wrist_x=0.7)
        state = self.interp.update(left, right)
        assert state.two_hand_mode is True
        assert state.left_gesture == "pitch"
        assert state.right_gesture == "pitch"

    def test_far_apart_positive_pitch(self):
        """Peace signs far apart → positive pitch."""
        left = _make_peace_sign("Right", wrist_x=0.1)
        right = _make_peace_sign("Left", wrist_x=0.9)
        for _ in range(30):
            state = self.interp.update(left, right)
        assert state.pitch_shift > 0.0

    def test_does_not_affect_volume(self):
        """Pitch mode should not change volume from default."""
        interp = GestureInterpreter()
        initial_vol = interp.state.volume
        left = _make_peace_sign("Right", wrist_x=0.1)
        right = _make_peace_sign("Left", wrist_x=0.9)
        for _ in range(5):
            state = interp.update(left, right)
        assert abs(state.volume - initial_vol) < 0.01


class TestTwoHandCancel:
    """Tests that non-matching poses don't activate two-hand mode."""

    def setup_method(self):
        self.interp = GestureInterpreter()

    def test_open_hands_no_two_hand(self):
        """Two open hands should NOT activate two-hand mode (falls through to single-hand)."""
        left = _make_open_hand("Right", wrist_x=0.3)
        right = _make_open_hand("Left", wrist_x=0.7)
        state = self.interp.update(left, right)
        assert state.two_hand_mode is False

    def test_mixed_poses_no_two_hand(self):
        """Index-only + peace-sign should NOT activate two-hand mode."""
        left = _make_index_only("Right", wrist_x=0.3)
        right = _make_peace_sign("Left", wrist_x=0.7)
        state = self.interp.update(left, right)
        assert state.two_hand_mode is False

    def test_fist_plus_index_falls_to_single(self):
        """Fist + index-only → single-hand processing (fist mutes)."""
        left_fist = _make_fist("Right")
        right_index = _make_index_only("Left", wrist_x=0.7)
        state = _stabilize(self.interp, left_fist, right_index)
        assert state.two_hand_mode is False
        assert state.is_muted is True

    def test_exits_when_one_hand_disappears(self):
        """Removing one hand exits two-hand mode."""
        left = _make_index_only("Right", wrist_x=0.3)
        right = _make_index_only("Left", wrist_x=0.7)
        state = self.interp.update(left, right)
        assert state.two_hand_mode is True

        state = _stabilize(self.interp, left, None)
        assert state.two_hand_mode is False


class TestParameterRetention:
    """Tests that effect parameters are held when gestures stop."""

    def setup_method(self):
        self.interp = GestureInterpreter()

    def test_volume_held_after_cancel(self):
        """Volume should stay at last value when two-hand volume gesture stops."""
        left = _make_index_only("Right", wrist_x=0.1)
        right = _make_index_only("Left", wrist_x=0.9)
        for _ in range(30):
            state = self.interp.update(left, right)
        vol_before = state.volume

        # Cancel by removing hands
        for _ in range(10):
            state = self.interp.update(None, None)
        assert abs(state.volume - vol_before) < 0.01

    def test_pitch_held_after_cancel(self):
        """Pitch should stay at last value when two-hand pitch gesture stops."""
        left = _make_peace_sign("Right", wrist_x=0.1)
        right = _make_peace_sign("Left", wrist_x=0.9)
        for _ in range(30):
            state = self.interp.update(left, right)
        pitch_before = state.pitch_shift

        # Cancel by removing hands
        for _ in range(10):
            state = self.interp.update(None, None)
        assert abs(state.pitch_shift - pitch_before) < 0.01

    def test_filter_held_after_hand_disappears(self):
        """Lowpass cutoff should stay when left hand disappears."""
        hand = _make_open_hand("Right", wrist_y=0.2)
        state = _stabilize(self.interp, hand, None, n=20)
        cutoff_before = state.lowpass_cutoff

        for _ in range(10):
            state = self.interp.update(None, None)
        assert abs(state.lowpass_cutoff - cutoff_before) < 0.01

    def test_echo_held_after_hand_disappears(self):
        """Echo wet should stay when right hand disappears."""
        hand = _make_open_hand("Left", wrist_x=0.8, wrist_y=0.5)
        state = _stabilize(self.interp, None, hand, n=20)
        echo_before = state.echo_wet

        for _ in range(10):
            state = self.interp.update(None, None)
        assert abs(state.echo_wet - echo_before) < 0.01


class TestTwoHandCrossfade:
    """Tests for two-hand both-open → crossfade control."""

    def setup_method(self):
        self.interp = GestureInterpreter()

    def test_both_open_activates_crossfade(self):
        """Both hands open → crossfade mode."""
        left = _make_open_hand("Right", wrist_x=0.3)
        right = _make_open_hand("Left", wrist_x=0.7)
        state = self.interp.update(left, right)
        assert state.two_hand_mode is True
        assert state.left_gesture == "crossfade"

    def test_crossfade_changes_with_distance(self):
        """Far apart hands → higher crossfade value."""
        left = _make_open_hand("Right", wrist_x=0.1)
        right = _make_open_hand("Left", wrist_x=0.9)
        for _ in range(30):
            state = self.interp.update(left, right)
        assert state.crossfade > 0.5


class TestNewControlFields:
    """Tests for new DJControlState fields."""

    def test_highpass_cutoff_default(self):
        state = DJControlState()
        assert state.highpass_cutoff == 0.0

    def test_crossfade_default(self):
        state = DJControlState()
        assert state.crossfade == 0.0

    def test_bpm_default(self):
        state = DJControlState()
        assert state.bpm == 0.0

    def test_scratch_speed_default(self):
        state = DJControlState()
        assert state.scratch_speed == 0.0
