#!/usr/bin/env python3
"""
DJ Digital - Control DJ effects with hand gestures!

Usage:
    python dj_main.py

Controls:
    Left hand:
      - Pinch (thumb+index): Volume control
      - Open hand up/down: Low-pass filter sweep
      - Fist: Mute
      - Thumb up: Play/Pause

    Right hand:
      - Pinch (thumb+index): Pitch shift
      - Open hand left/right: Echo wet mix
      - Open hand up/down: Echo delay time
      - Fist: Reverb freeze
"""

import sys
import os

# Add project root to path for module imports
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PyQt6.QtWidgets import QApplication
from gui.dj_main_window import DJMainWindow


def main():
    app = QApplication(sys.argv)

    # Dark theme
    app.setStyle("Fusion")

    window = DJMainWindow()
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
