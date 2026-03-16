# DJ Digital

Ứng dụng DJ điều khiển bằng cử chỉ tay. Load nhạc lên và dùng 2 tay trước camera để điều khiển các hiệu ứng DJ real-time.

## Cách chạy

```bash
docker compose build && docker compose up dj-digital
```

Chạy tests:
```bash
docker compose run --rm tests
```

## Hướng dẫn sử dụng

### Tay trái (Filter / Transport)

| Cử chỉ | Hiệu ứng |
|---|---|
| Pinch (chụm ngón cái + trỏ) | **Volume** — gần = nhỏ, xa = to |
| Tay mở, di lên/xuống | **Low-pass filter** — trên = mở hết, dưới = bass only |
| Nắm tay (fist) | **Mute** — tắt tiếng, thả ra là có tiếng lại |
| Giơ ngón cái (thumbs up) | **Play/Pause** — toggle |

### Tay phải (Effects)

| Cử chỉ | Hiệu ứng |
|---|---|
| Pinch (chụm ngón cái + trỏ) | **Pitch shift** — gần = hạ tone, xa = lên tone |
| Tay mở, di trái/phải | **Echo wet** — trái = dry, phải = echo nhiều |
| Tay mở, di lên/xuống | **Echo delay** — trên = delay ngắn, dưới = delay dài |
| Nắm tay (fist) | **Reverb freeze** — giữ âm lơ lửng, thả ra để tiếp tục |

### Mẹo

- Giữ tay trong khung hình camera và cử chỉ rõ ràng
- Gesture cần giữ ~3 frame mới kích hoạt (tránh nhận nhầm)
- Có dead zone cho pitch — pinch nhẹ sẽ không đổi tone
- Bỏ tay ra khỏi camera → mute/freeze tự tắt, các hiệu ứng decay từ từ về neutral

---

## Cấu trúc project

```
ai-music/
├── dj_main.py              # Entry point
├── config.py               # Camera & hand detection settings
├── dj_config.py            # DJ-specific config (thresholds, effects, GUI)
├── dj/
│   ├── audio_engine.py     # Audio playback + effects processing
│   ├── effects.py          # 4 audio effects (filter, pitch, echo, reverb)
│   └── gesture_interpreter.py  # Hand landmarks → DJ controls
├── gui/
│   ├── dj_main_window.py   # Main window (kết nối camera + audio + controls)
│   ├── dj_camera_widget.py # Camera feed + hand overlay
│   └── dj_controls_display.py  # Panel hiển thị effect levels + waveform
├── hand_tracking/
│   ├── detector.py         # MediaPipe HandLandmarker wrapper
│   ├── hand_data.py        # HandData dataclass
│   └── utils.py            # distance(), finger_curl_ratio(), thumb_curl_ratio()
├── tests/
│   ├── test_dj_audio_engine.py
│   ├── test_dj_effects.py
│   └── test_gesture_interpreter.py
├── Dockerfile
├── docker-compose.yml
└── requirements.txt
```

---

## Chi tiết implementation

### 1. Hand Tracking (`hand_tracking/`)

**Công nghệ:** MediaPipe HandLandmarker (float16 model)

**Cách hoạt động:**
- `detector.py`: Wrap MediaPipe tasks API, chạy ở mode VIDEO (không phải LIVE_STREAM)
- Mỗi frame camera → detect tối đa 2 tay → trả về list `HandData`
- Mỗi `HandData` chứa 21 landmark points (x, y, z normalized 0-1), handedness ("Left"/"Right"), confidence score
- **Mirror mode**: MediaPipe trả "Left" = tay phải user, "Right" = tay trái user (vì camera selfie flip)

**`utils.py` — Các hàm tính toán gesture:**
- `distance(p1, p2)`: Khoảng cách Euclidean giữa 2 điểm 3D
- `finger_curl_ratio(landmarks, tip_idx, mcp_idx)`: Tỉ lệ co ngón tay (0.0 = co hết, 1.0 = duỗi thẳng). Tính bằng: khoảng cách thẳng tip→mcp / tổng chiều dài các đốt xương
- `thumb_curl_ratio(landmarks)`: Tương tự nhưng dùng bone structure riêng cho ngón cái (CMC→MCP→IP→TIP)

**Muốn chỉnh:**
- `config.py` → `HAND_MIN_DETECTION_CONFIDENCE`: Tăng lên nếu detect sai nhiều, giảm nếu hay mất tay
- `config.py` → `HAND_MODEL_COMPLEXITY`: 0=lite (nhanh), 1=full (chính xác hơn, chậm hơn)

---

### 2. Gesture Interpreter (`dj/gesture_interpreter.py`)

**Nhiệm vụ:** Chuyển 21 landmarks → `DJControlState` (volume, pitch, filter, echo, reverb, mute, play/pause)

**Phân loại gesture:**

Mỗi frame, tính:
- `_all_curls()`: curl ratio của 4 ngón (index, middle, ring, pinky)
- `thumb_curl_ratio()`: curl riêng cho ngón cái
- `_pinch_distance()`: khoảng cách giữa đầu ngón cái (landmark 4) và đầu ngón trỏ (landmark 8)

Từ đó phân loại:
- **Fist**: tất cả curl < 0.4 (kể cả ngón cái)
- **Open**: tất cả curl > 0.7
- **Pinch**: khoảng cách ngón cái-trỏ < threshold
- **Thumbs up**: ngón cái duỗi (curl > 0.8) + 4 ngón còn lại co

**Các cơ chế chống nhiễu:**

1. **Hysteresis** — Ngưỡng vào khác ngưỡng ra:
   - Fist: vào khi curl < 0.4, ra khi curl > 0.55
   - Open: vào khi curl > 0.7, ra khi curl < 0.6
   - Pinch: vào khi distance < 0.12, ra khi distance > 0.10
   - → Tránh nhảy qua lại khi tay ở vùng ranh giới

2. **Stability counter** (`_GestureTracker`):
   - Phải detect cùng gesture N frame liên tiếp mới kích hoạt (mặc định N=3)
   - Nếu gesture nhảy qua lại giữa 2 loại → giữ nguyên gesture cũ

3. **EMA smoothing** (Exponential Moving Average):
   - Tất cả giá trị continuous (volume, filter, pitch, echo) đều qua EMA
   - `new_value = alpha * raw + (1-alpha) * previous`
   - Alpha = 0.15 (thấp = mượt hơn, phản hồi chậm hơn)

4. **Dead zone** cho pitch:
   - Pitch trong khoảng -0.15 đến +0.15 = 0 (không đổi)
   - Tránh pitch shift nhẹ do nhiễu

5. **Smooth release**:
   - Khi bỏ tay ra, giá trị decay từ từ về neutral (qua EMA) thay vì nhảy đột ngột

6. **Confidence threshold** = 0.80:
   - Chỉ xử lý gesture khi MediaPipe confidence > 80%

**Muốn chỉnh:**
- `dj_config.py` → `DJ_SMOOTHING_ALPHA`: Tăng (vd 0.3) = phản hồi nhanh nhưng giật hơn. Giảm (vd 0.08) = mượt hơn nhưng delay
- `dj_config.py` → `DJ_GESTURE_STABILITY_FRAMES`: Tăng = ít nhận nhầm nhưng chậm kích hoạt. Giảm = nhanh nhưng dễ false positive
- `dj_config.py` → `DJ_CONFIDENCE_THRESHOLD`: Tăng = chỉ nhận khi rất chắc chắn
- `dj_config.py` → `DJ_PITCH_DEAD_ZONE`: Tăng = vùng không đổi pitch rộng hơn

---

### 3. Audio Effects (`dj/effects.py`)

**4 hiệu ứng, xử lý trên numpy array float32 stereo:**

#### LowPassFilter
- **Thuật toán**: Butterworth IIR bậc 4 (dùng `scipy.signal.butter` + `sosfilt`)
- **Mapping**: cutoff_norm 0→1 map logarithmic sang 200Hz→20kHz (log scale cho cảm giác tự nhiên)
- **State**: Giữ filter state (`zi`) riêng cho mỗi channel (left/right) để tránh artifact giữa các chunk
- **Bypass**: Khi cutoff >= 19950Hz → trả chunk nguyên bản (tiết kiệm CPU)
- **Chỉnh**: `DJ_FILTER_MIN_HZ`, `DJ_FILTER_MAX_HZ`

#### PitchShifter
- **Thuật toán**: Resampling bằng `np.interp` (linear interpolation)
- **Cách hoạt động**: Thay đổi tốc độ đọc source audio. Pitch lên = đọc nhanh hơn (cần nhiều sample hơn), pitch xuống = đọc chậm hơn
- **Giống vinyl**: Đổi cả pitch lẫn speed (không phải time-stretch)
- **Range**: ±6 semitones (nửa cung). Tính ratio = 2^(semitones/12)
- **Chỉnh**: `DJ_PITCH_RANGE_SEMITONES`

#### Echo
- **Thuật toán**: Circular delay buffer với feedback
- **Cách hoạt động**: output[i] = input[i] + wet * buffer[read_pos], rồi ghi buffer[write_pos] = input[i] + feedback * buffer[read_pos]
- **Delay**: 50ms → 500ms (map từ tay phải Y position)
- **Feedback**: 0.4 (echo lặp lại nhỏ dần). Tăng = echo kéo dài hơn, >1.0 = feedback loop vô hạn (tránh!)
- **Chỉnh**: `DJ_ECHO_MIN_MS`, `DJ_ECHO_MAX_MS`, `DJ_ECHO_FEEDBACK`, `DJ_ECHO_MAX_WET`

#### Reverb
- **Thuật toán**: Schroeder reverb = 4 comb filters (parallel) + 2 allpass filters (series)
- **Comb filters**: Delay 29.7ms, 37.1ms, 41.1ms, 43.7ms (prime-ish numbers tránh resonance). Feedback = 0.84
- **Allpass filters**: Delay 5.0ms, 1.7ms. Gain = 0.7
- **Mix**: 75% dry + 25% wet (reverb nhẹ, không quá đậm)
- **Freeze mode**: Capture reverb tail cuối cùng (2048 samples) và loop lại. Mix = 30% input + 70% frozen tail → âm thanh "treo" lơ lửng

---

### 4. Audio Engine (`dj/audio_engine.py`)

**Công nghệ:** pygame.mixer (SDL audio backend)

**Tại sao pygame mà không phải sounddevice?**
- sounddevice dùng PortAudio — không hoạt động trong Docker container (không tìm được audio device)
- pygame.mixer dùng SDL — hoạt động tốt qua PulseAudio socket mount

**Cách hoạt động:**

1. **Load file**:
   - MP3 → `pydub.AudioSegment` (cần ffmpeg) → convert sang float32 numpy
   - WAV/FLAC/OGG → `soundfile.read()` → float32 numpy
   - Tất cả được resample về 44100Hz stereo

2. **Playback loop** (background thread):
   ```
   while playing:
       chunk = read 0.5s from audio data
       chunk = PitchShifter(chunk)
       chunk = LowPassFilter(chunk)
       chunk = Echo(chunk)
       chunk = Reverb(chunk)
       chunk = chunk * volume (or *0 if muted)
       clip to [-1, 1]
       convert float32 → int16
       pygame.mixer.Sound(buffer=int16_bytes)
       channel.play(sound)
       wait for channel to finish → next chunk
   ```

3. **Thread safety**: `_control` state được protect bởi `threading.Lock`. Main thread ghi (từ gesture interpreter), playback thread đọc.

4. **Loop**: Khi hết bài → quay lại đầu (modulo playhead)

**Muốn chỉnh:**
- `CHUNK_DURATION = 0.5`: Giảm (vd 0.2) = phản hồi effect nhanh hơn nhưng overhead cao hơn. Tăng = ít overhead nhưng effect thay đổi có delay
- `dj_config.py` → `DJ_SAMPLE_RATE`: 44100 là chuẩn CD. 22050 nếu muốn nhẹ hơn
- `dj_config.py` → `DJ_BUFFER_SIZE`: Buffer cho pygame.mixer. Nhỏ = latency thấp nhưng có thể bị crackling

---

### 5. GUI (`gui/`)

**Framework:** PyQt6

**3 thành phần chính:**

#### `dj_main_window.py` — Cửa sổ chính
- Kết nối tất cả: camera thread → gesture interpreter → audio engine → controls display
- Layout: Camera (trái, 75%) + Controls panel (phải, 25%)
- `_on_frame()`: Mỗi frame camera → phân loại tay trái/phải → interpret gesture → update audio + UI
- Waveform timer: Update vị trí phát 20fps

#### `dj_camera_widget.py` — Camera feed
- `DJCameraThread` (QThread): Capture frame → MediaPipe detect → draw landmarks → emit signal
- `DJCameraWidget` (QLabel): Hiển thị frame + overlay gesture label + pinch line visualization

#### `dj_controls_display.py` — Panel điều khiển
- Load Track button → mở QFileDialog tại `/music` (Docker mount)
- Track name + status (Playing/Paused/MUTED)
- `WaveformBar`: Custom painted widget hiển thị progress + playhead
- 5 `EffectBar` (QProgressBar): Volume, Filter, Pitch, Echo, Reverb
- Gesture Guide: Bảng hướng dẫn cử chỉ tay

---

### 6. Docker

**Dockerfile:**
- Base: `python:3.11-slim`
- System deps: OpenCV (libgl1), PyQt6 (libxcb-*), SDL/pygame (libsdl2-*), ffmpeg, libsndfile1
- MediaPipe model: Download `hand_landmarker.task` lúc build
- OpenCV fix: Uninstall `opencv-contrib-python` (conflict Qt plugins) → install `opencv-contrib-python-headless`

**docker-compose.yml:**
- Mount X11 socket (`/tmp/.X11-unix`) cho GUI display
- Mount PulseAudio socket (`/run/pulse`) cho audio output (rw mode)
- Mount `~/Music:/music:ro` để load nhạc từ host
- Mount camera device (`/dev/video0`)
- `network_mode: host` cho X11 access

---

## Dependencies

| Package | Mục đích |
|---|---|
| mediapipe | Hand landmark detection |
| opencv-python-headless | Camera capture + image processing |
| pygame | Audio playback (SDL backend) |
| PyQt6 | GUI framework |
| numpy | Array processing cho audio + landmarks |
| scipy | Butterworth filter (low-pass) |
| pydub | Load MP3 files |
| soundfile | Load WAV/FLAC/OGG files |
| pytest | Testing |

System: `ffmpeg` (MP3 decode), `libsndfile1` (audio I/O), `libsdl2` (pygame audio)
