"""
Configuration for DJ Digital app.
Reuses camera & hand detection settings from config.py.
"""

# ─── Gesture Thresholds ──────────────────────────────────────────
DJ_PINCH_THRESHOLD = 0.06  # Thumb-index distance below this = pinching
DJ_PINCH_RELEASE_THRESHOLD = 0.10  # Must exceed this to exit pinch (hysteresis)
DJ_FIST_CURL_THRESHOLD = 0.4  # All curls below this = fist
DJ_FIST_RELEASE_THRESHOLD = 0.55  # Must exceed this to exit fist (hysteresis)
DJ_OPEN_CURL_THRESHOLD = 0.7  # All curls above this = open hand
DJ_OPEN_RELEASE_THRESHOLD = 0.6  # Below this to exit open (hysteresis)
DJ_GESTURE_COOLDOWN_MS = 600  # Cooldown for discrete triggers (play/pause)
DJ_SMOOTHING_ALPHA = 0.15  # EMA smoothing for continuous controls (lower = smoother)
DJ_CONFIDENCE_THRESHOLD = 0.80  # Minimum hand detection confidence
DJ_GESTURE_STABILITY_FRAMES = 3  # Must detect same gesture N frames to activate
DJ_PITCH_DEAD_ZONE = 0.15  # Dead zone in center for pitch shift (-0.15 to +0.15 = 0)

# ─── Two-Hand Pose Detection ─────────────────────────────────────
DJ_INDEX_ONLY_EXTENDED_MIN = 0.40  # Index curl must be above this to count as "up"
DJ_INDEX_ONLY_CURLED_MAX = 0.60  # Other fingers must be below this to count as "down"
DJ_INDEX_ONLY_HOLD_EXTENDED = 0.30  # Hysteresis: index can drop to this and still hold
DJ_INDEX_ONLY_HOLD_CURLED = 0.70  # Hysteresis: others can rise to this and still hold
DJ_PEACE_EXTENDED_MIN = 0.40  # Index+middle curl must be above this
DJ_PEACE_CURLED_MAX = 0.60  # Ring+pinky must be below this
DJ_PEACE_HOLD_EXTENDED = 0.30  # Hysteresis for extended fingers
DJ_PEACE_HOLD_CURLED = 0.70  # Hysteresis for curled fingers
DJ_TWO_HAND_STABILITY_FRAMES = 2  # Fewer frames needed to enter two-hand mode
DJ_DEBUG_CURLS = True  # Show curl debug overlay on camera

# ─── Two-Hand Distance Controls ─────────────────────────────────
DJ_VOLUME_MIN_DIST = 0.03  # Min distance between index fingers (2 hands) → volume 0
DJ_VOLUME_MAX_DIST = 0.50  # Max distance → volume 1.0
DJ_PITCH_MIN_DIST = 0.03  # Min avg distance between index+middle pairs → pitch -1
DJ_PITCH_MAX_DIST = 0.50  # Max avg distance → pitch +1
DJ_TWO_HAND_SMOOTHING_ALPHA = 0.20  # EMA alpha for two-hand controls (slightly faster)
DJ_CROSSFADE_MIN_DIST = 0.10  # Min wrist distance for crossfade (hands close = Deck A)
DJ_CROSSFADE_MAX_DIST = 0.90  # Max wrist distance for crossfade (hands far = Deck B)
DJ_CROSSFADE_SMOOTHING_ALPHA = 0.08  # EMA alpha for crossfade (slower = less jumpy)

# ─── Effect Ranges ───────────────────────────────────────────────
DJ_PITCH_RANGE_SEMITONES = 6  # +/- semitones
DJ_FILTER_MIN_HZ = 200
DJ_FILTER_MAX_HZ = 20000
DJ_HPF_MIN_HZ = 20  # High-pass filter minimum (off)
DJ_HPF_MAX_HZ = 5000  # High-pass filter maximum
DJ_SCRATCH_SENSITIVITY = 15.0  # Multiplier for wrist X velocity → scratch speed
DJ_ECHO_MIN_MS = 50
DJ_ECHO_MAX_MS = 500
DJ_ECHO_MAX_WET = 0.7
DJ_ECHO_FEEDBACK = 0.4  # Echo feedback amount

# ─── Audio ───────────────────────────────────────────────────────
DJ_SAMPLE_RATE = 44100
DJ_BUFFER_SIZE = 512  # ~12ms latency (more stable than 256 for DSP)
DJ_SUPPORTED_FORMATS = [".wav", ".flac", ".ogg", ".mp3"]

# ─── GUI ─────────────────────────────────────────────────────────
DJ_WINDOW_TITLE = "DJ Digital"
DJ_WINDOW_WIDTH = 1100
DJ_WINDOW_HEIGHT = 750
DJ_ACCENT_COLOR = "#00D4FF"  # Cyan accent
DJ_WAVEFORM_HEIGHT = 100
