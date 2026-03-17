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

---

## Hướng dẫn sử dụng

### Điều khiển 2 tay (Two-Hand Gestures)

Cả 2 tay cần hiển thị cùng 1 pose để kích hoạt:

| Cử chỉ | Hiệu ứng | Mô tả |
|---|---|---|
| **Index only** (chỉ giơ ngón trỏ) | **Volume** | Khoảng cách 2 ngón trỏ = âm lượng. Gần = nhỏ, xa = to |
| **Peace sign** (ngón trỏ + giữa) | **Pitch shift** | Khoảng cách trung bình 2 cặp ngón trỏ+giữa = pitch. Gần = hạ tone, xa = lên tone (+-6 semitones) |
| **Tay mở** (tất cả ngón giơ) | **Crossfade A<->B** | Khoảng cách 2 cổ tay = crossfade giữa Deck A và Deck B. Gần = Deck A, xa = Deck B |

**Cách sử dụng:** Giơ cả 2 tay trước camera với cùng 1 pose. Pose khác nhau sẽ không kích hoạt.

### Tay trái (Filter / Mute / Scratch)

| Cử chỉ | Hiệu ứng | Mô tả |
|---|---|---|
| Tay mở, di lên/xuống | **Low-pass filter** | Lọc tần số cao. Trên = mở hết (nghe đầy đủ), dưới = chỉ còn bass |
| Nắm tay (fist) | **Mute** | Tắt tiếng. Thả ra là có tiếng lại |
| Tay idle, di ngang | **Scratch** | Mô phỏng kéo đĩa vinyl. Di tay sang phải = forward, sang trái = reverse. Tốc độ di chuyển = tốc độ scratch |

### Tay phải (Echo / Reverb / HPF)

| Cử chỉ | Hiệu ứng | Mô tả |
|---|---|---|
| Tay mở, di lên/xuống | **Echo** | Trên = echo nhiều (wet), dưới = echo ít. Đồng thời điều chỉnh echo delay |
| Nắm tay (fist) | **Reverb freeze** | Giữ âm thanh reverb "treo" lơ lửng. Thả ra để tiếp tục |
| Tay idle, di lên/xuống | **High-pass filter** | Lọc tần số thấp (cắt bass). Trên = cắt bass nhiều, dưới = tắt filter |

### Phím tắt (Keyboard)

| Phím | Chức năng | Mô tả |
|---|---|---|
| **Space** | Play/Pause | Dừng/tiếp tục phát nhạc |
| **T** | Tap Tempo | Nhấn 3+ lần để set BPM. Echo sẽ tự động snap vào nhịp nhạc (1/4, 1/8 note...) |
| **L** | Loop | Lần 1 = đặt điểm bắt đầu. Lần 2 = đặt điểm kết thúc (bắt đầu loop). Lần 3 = thoát loop |
| **1** | Chọn Deck A | Track tiếp theo sẽ load vào Deck A |
| **2** | Chọn Deck B | Track tiếp theo sẽ load vào Deck B |

---

## Các Effects và chức năng

### Audio Effects (6 effects)

#### 1. Low-Pass Filter (LPF)
- **Chức năng DJ:** Lọc bỏ tần số cao, chỉ giữ lại bass và mid. Đây là kỹ thuật cơ bản nhất khi transition giữa 2 bài — "cắt treble" để làm mềm trước khi chuyển bài.
- **Thuật toán:** Butterworth IIR bậc 4, dải 200Hz-20kHz (log scale)
- **Điều khiển:** Tay trái mở + vị trí Y

#### 2. High-Pass Filter (HPF)
- **Chức năng DJ:** Lọc bỏ tần số thấp (bass, kick drum). Kết hợp với LPF tạo thành frequency isolator đầy đủ. Cắt bass rồi đem bass trở lại tạo tension và release — cốt lõi của DJ mixing.
- **Thuật toán:** Butterworth IIR bậc 4, dải 20Hz-5kHz (log scale)
- **Điều khiển:** Tay phải idle + vị trí Y

#### 3. Pitch Shifter
- **Chức năng DJ:** Đổi cao độ (pitch) của nhạc. Giống vinyl turntable — đổi cả pitch lẫn speed. Tăng pitch = nhạc nhanh hơn và cao hơn, hạ pitch = chậm và trầm hơn.
- **Thuật toán:** Resampling bằng linear interpolation. Range +-6 semitones
- **Điều khiển:** 2 tay peace sign + khoảng cách

#### 4. Echo / Delay
- **Chức năng DJ:** Tạo tiếng vọng lại. Echo được sử dụng để tạo không gian, làm dày âm thanh, hoặc tạo build-up trước drop.
- **Beat-sync:** Khi đã set BPM (phím T), echo delay tự động snap vào subdivision gần nhất (1/1, 1/2, 1/4, 1/8, 1/16 beat) — giống DJ chuyên nghiệp.
- **Thuật toán:** Circular delay buffer với feedback 0.4. Delay 50-500ms
- **Điều khiển:** Tay phải mở + vị trí Y (wet + delay)

#### 5. Reverb (Schroeder)
- **Chức năng DJ:** Tạo cảm giác không gian rộng (hall, room). Reverb freeze giữ âm thanh "treo" — thường dùng ở cuối phrase hoặc trước khi drop.
- **Thuật toán:** 4 comb filters song song + 2 allpass filters nối tiếp. Mix 75% dry + 25% wet
- **Freeze mode:** Capture reverb tail và loop lại (30% input + 70% frozen tail)
- **Điều khiển:** Tay phải nắm tay (fist) = freeze on/off

#### 6. Scratch / Vinyl Simulation
- **Chức năng DJ:** Mô phỏng kéo đĩa vinyl qua lại — hiệu ứng đặc trưng của DJ. Tạo âm thanh "wicky-wicky" khi di tay nhanh qua lại.
- **Cách hoạt động:** Theo dõi tốc độ di chuyển ngang (X velocity) của cổ tay. Tốc độ dương = forward, âm = reverse. Âm thanh thay đổi tương ứng.
- **Điều khiển:** Tay trái idle + di ngang

### Các chức năng khác

#### 7. Loop
- **Chức năng DJ:** Lặp đi lặp lại một đoạn nhạc. Cần thiết khi transition (kéo dài outro), tạo build-up, hoặc giữ rhythm trong khi mix.
- **Cách dùng:** Nhấn L đặt điểm bắt đầu -> nhấn L đặt điểm kết thúc -> nhạc sẽ loop giữa 2 điểm -> nhấn L lần nữa để thoát
- **Điều khiển:** Phím L (3 trạng thái: set start -> set end -> clear)

#### 8. Tap Tempo / Beat Sync
- **Chức năng DJ:** Set BPM bằng tay để echo tự động snap vào nhịp nhạc. Thay vì echo delay ngẫu nhiên, echo sẽ rơi đúng vào nhịp 1/4, 1/8... nghe chuyên nghiệp hơn nhiều.
- **Cách dùng:** Nhấn T theo nhịp nhạc (ít nhất 3 lần). BPM sẽ hiển thị trên UI. Echo delay tự động snap vào beat subdivision gần nhất.
- **Điều khiển:** Phím T

#### 9. Dual Deck + Crossfade
- **Chức năng DJ:** Load 2 bài nhạc (Deck A và Deck B), blend giữa chúng bằng crossfade. Đây là nền tảng của DJ mixing — hoà outro bài này với intro bài kia.
- **Cách dùng:**
  1. Load bài 1 (tự động vào Deck A)
  2. Nhấn phím **2** để chọn Deck B
  3. Click "Load Track" để load bài 2 vào Deck B
  4. Giơ cả 2 tay mở trước camera — khoảng cách = vị trí crossfade (gần = Deck A, xa = Deck B)
- **Crossfade:** Equal-power crossfade (cos/sin) để âm lượng không bị lõm khi ở giữa
- **Điều khiển:** 2 tay mở + khoảng cách (gesture), phím 1/2 (chọn deck)

---

## Mẹo sử dụng

- Giữ tay trong khung hình camera và cử chỉ rõ ràng
- Gesture 1 tay cần giữ ~3 frame mới kích hoạt (tránh nhận nhầm). Gesture 2 tay kích hoạt ngay lập tức
- Có dead zone cho pitch — cử chỉ nhẹ sẽ không đổi tone
- Bỏ tay ra khỏi camera -> các thông số effect **giữ nguyên** (không reset về default)
- Debug overlay hiển thị trạng thái ngón tay (I^ = ngón trỏ duỗi, Mv = ngón giữa gập). Tắt bằng `DJ_DEBUG_CURLS = False` trong `dj_config.py`
- Crossfade chỉ hoạt động khi cả 2 deck đã load nhạc

---

## Cấu trúc project

```
ai-music/
├── dj_main.py              # Entry point
├── config.py               # Camera & hand detection settings
├── dj_config.py            # DJ-specific config (thresholds, effects, GUI)
├── dj/
│   ├── audio_engine.py     # Dual-deck audio playback + effects chain
│   ├── effects.py          # 5 audio effects (LPF, HPF, pitch, echo, reverb)
│   └── gesture_interpreter.py  # Hand landmarks -> DJ controls
├── gui/
│   ├── dj_main_window.py   # Main window (camera + audio + controls + keyboard)
│   ├── dj_camera_widget.py # Camera feed + hand overlay + debug info
│   └── dj_controls_display.py  # Dual-deck panel, effect bars, gesture guide
├── hand_tracking/
│   ├── detector.py         # MediaPipe HandLandmarker wrapper
│   ├── hand_data.py        # HandData dataclass
│   └── utils.py            # distance(), finger_curl_ratio(), etc.
├── tests/
│   ├── test_dj_audio_engine.py
│   ├── test_dj_effects.py
│   └── test_gesture_interpreter.py
├── Dockerfile
├── docker-compose.yml
└── requirements.txt
```

---

## Dependencies

| Package | Mục đích |
|---|---|
| mediapipe | Hand landmark detection |
| opencv-python-headless | Camera capture + image processing |
| pygame | Audio playback (SDL backend, dual deck) |
| PyQt6 | GUI framework |
| numpy | Array processing cho audio + landmarks |
| scipy | Butterworth filter (LPF + HPF) |
| pydub | Load MP3 files |
| soundfile | Load WAV/FLAC/OGG files |
| pytest | Testing |

System: `ffmpeg` (MP3 decode), `libsndfile1` (audio I/O), `libsdl2` (pygame audio)
