FROM python:3.11-slim

# Install system dependencies for OpenCV, MediaPipe, PyQt6, and audio
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    libgl1 \
    libglx-mesa0 \
    libglib2.0-0 \
    libsm6 \
    libxext6 \
    libxrender1 \
    libfontconfig1 \
    libxkbcommon0 \
    libxkbcommon-x11-0 \
    libdbus-1-3 \
    libegl1 \
    libxcb-xinerama0 \
    libxcb-cursor0 \
    libxcb-keysyms1 \
    libxcb-shape0 \
    libxcb-icccm4 \
    libxcb-image0 \
    libxcb-render-util0 \
    libxcb-randr0 \
    libportaudio2 \
    libsdl2-mixer-2.0-0 \
    libsdl2-2.0-0 \
    ffmpeg \
    libsndfile1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
# Install deps, then replace OpenCV GUI variants with headless
# (mediapipe pulls opencv-contrib-python which bundles Qt plugins that conflict with PyQt6)
RUN pip install --no-cache-dir -r requirements.txt && \
    pip uninstall -y opencv-python opencv-contrib-python 2>/dev/null; true && \
    pip install --no-cache-dir opencv-contrib-python-headless>=4.8

# Download MediaPipe hand landmarker model
RUN mkdir -p /app/assets/models && \
    curl -L -o /app/assets/models/hand_landmarker.task \
    https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/latest/hand_landmarker.task

COPY . .

# Set environment for Qt to work in container
ENV QT_QPA_PLATFORM=xcb
ENV DISPLAY=:0

CMD ["python", "dj_main.py"]
