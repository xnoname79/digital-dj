"""Tests for DJ audio engine (smoke tests without audio device)."""

from dj.audio_engine import DJAudioEngine
from dj.gesture_interpreter import DJControlState


class TestDJAudioEngine:
    def test_engine_creation(self):
        engine = DJAudioEngine()
        assert not engine.is_loaded
        assert engine.filename == ""
        assert engine.duration_seconds == 0.0

    def test_update_controls(self):
        engine = DJAudioEngine()
        state = DJControlState(volume=0.5, is_muted=True)
        engine.update_controls(state)
        # Should not crash

    def test_shutdown_without_init(self):
        engine = DJAudioEngine()
        engine.shutdown()  # Should not crash

    def test_get_waveform_empty(self):
        engine = DJAudioEngine()
        waveform = engine.get_waveform_data(100)
        assert len(waveform) == 100
        assert all(v == 0.0 for v in waveform)

    def test_seek_without_load(self):
        engine = DJAudioEngine()
        engine.seek(0.5)  # Should not crash
