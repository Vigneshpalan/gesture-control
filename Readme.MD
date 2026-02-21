# ✋ Touchless Touchscreen — Gesture Control for Windows

Control your Windows laptop like a touchscreen phone — no touching required. Uses your webcam and hand gestures to move the cursor, click, scroll, resize, and manage windows in real time.

Built with [MediaPipe](https://ai.google.dev/edge/mediapipe/solutions/vision/hand_landmarker) (Tasks API, 0.10+), OpenCV, and PyAutoGUI.

---

## 📋 Requirements

- Windows 10 or 11
- Python 3.8+
- A working webcam
- The following Python packages:

```bash
pip install mediapipe opencv-python pyautogui
```

---

## ⚡ Quick Start

**1. Clone or download the project**

```bash
git clone https://github.com/yourname/gesture-control.git
cd gesture-control
```

**2. Install dependencies**

```bash
pip install mediapipe opencv-python pyautogui
```

**3. Download the hand tracking model** *(one-time, ~9 MB)*

```bash
python gesture_control.py --download-model
```

**4. Run it**

```bash
python gesture_control.py
```

A webcam preview window will open. Show your hand to the camera and start controlling your screen. Press **Q** to quit.

---

## 🖐 Gesture Reference

### Cursor Control

| Gesture | Action |
|---|---|
| ☝️ Index finger only | Move cursor |
| 🤏 Pinch (thumb + index, hold briefly) | Left click |
| ✌️ Index + middle fingers | Scroll up / down |
| 🖐 Open palm (4+ fingers extended) | Freeze cursor |

### Window Control

| Gesture | Action |
|---|---|
| ✊ Fist + swipe **up** fast | Maximize window |
| ✊ Fist + swipe **down** fast | Minimize window |
| ✊ Fist + hold (~0.4s) then move | Drag / move window |
| 🤏 Pinch + spread fingers **apart** | Resize window bigger |
| 🤏 Pinch + squeeze fingers **in** | Resize window smaller |

> **Tips for best results:**
> - Keep your hand 30–60 cm from the camera
> - Use in good lighting
> - **For clicking:** hold the pinch for a beat — it confirms over 3 frames to avoid misfires
> - **For dragging:** hold the fist still for ~0.4s, then move — the window won't budge until your hand crosses a small deadzone, preventing accidental nudges
> - Only one hand is tracked at a time
> - The HUD dots in the top-right corner show which fingers are detected (T I M R P)

---

## 🗂 Project Structure

```
gesture-control/
├── gesture_control.py      # Main script
├── hand_landmarker.task    # MediaPipe model (auto-downloaded on first run)
└── README.md
```

---

## ⚙️ Configuration

At the top of `gesture_control.py` you'll find a config block you can tweak:

| Variable | Default | Description |
|---|---|---|
| `CAMERA_INDEX` | `0` | Webcam device index (change if using external cam) |
| `SMOOTHING` | `12` | Cursor smoothing frames — higher = smoother, slightly more lag |
| `CLICK_COOLDOWN` | `0.55` | Seconds between clicks (prevents accidental double-clicks) |
| `PINCH_ON` | `0.038` | Normalised distance to trigger a pinch — fingers must nearly touch |
| `PINCH_OFF` | `0.060` | Normalised distance at which pinch releases (hysteresis) |
| `PINCH_CONFIRM_FRAMES` | `3` | Frames pinch must be held before a click fires |
| `FIST_SWIPE_VEL` | `16` | Speed threshold (px/frame) for swipe gestures |
| `DRAG_HOLD_FRAMES` | `22` | Fist frames held before drag mode activates (~0.4s at 60fps) |
| `DRAG_DEADZONE` | `12` | Pixels hand must move before window actually starts dragging |
| `RESIZE_SCALE` | `4.0` | Sensitivity multiplier for pinch-to-resize |

---

## 🛠 How It Works

1. **Capture** — OpenCV reads frames from your webcam at up to 60 fps.
2. **Track** — MediaPipe's `HandLandmarker` (Tasks API) detects 21 hand landmarks per frame asynchronously via a live-stream callback.
3. **Classify** — Finger extension states and pinch distance are computed from landmarks to identify gestures.
4. **Confirm** — Ambiguous gestures like pinch and drag require the pose to be held for a minimum number of frames before any action fires, preventing accidental triggers.
5. **Act** — PyAutoGUI moves the cursor and fires mouse events; Win32 API (`ctypes.windll.user32`) handles window maximize, minimize, move, and resize.
6. **Smooth** — A 12-frame rolling average on cursor position cuts jitter without adding noticeable lag.

---

## 🐛 Troubleshooting

**`Cannot find reference 'solutions' in 'mediapipe'`**
You have MediaPipe 0.10+. This script uses the new Tasks API — make sure you're running the latest version of `gesture_control.py`.

**Hand not detected**
Try improving lighting, move your hand closer to the camera, or use a plain background behind your hand.

**Wrong camera opening**
Change `CAMERA_INDEX = 0` to `1` or `2` if you have multiple cameras.

**Pinch click not firing**
Make sure your thumb and index fingertips are nearly touching and hold the pose for a moment. If it still won't trigger, lower `PINCH_ON` slightly (e.g. `0.045`).

**Pinch firing by accident**
Raise `PINCH_ON` (e.g. `0.030`) or increase `PINCH_CONFIRM_FRAMES` to `5`.

**Drag activating too easily / too hard**
Adjust `DRAG_HOLD_FRAMES` — increase it to require a longer hold, decrease it to activate faster. Also increase `DRAG_DEADZONE` if the window jumps on activation.

**Cursor still too jittery**
Increase `SMOOTHING` to `16` or `20`.

**Swipe gestures triggering too easily**
Increase `FIST_SWIPE_VEL` from `16` to `22` or higher.

---

## 📦 Dependencies

| Package | Purpose |
|---|---|
| `mediapipe` | Hand landmark detection (Tasks API) |
| `opencv-python` | Webcam capture and preview window |
| `pyautogui` | Mouse cursor and click control |
| `ctypes` (stdlib) | Win32 API for window management |

---

## 📄 License

MIT — free to use, modify, and distribute.