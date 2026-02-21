"""
✋ Touchless Touchscreen — Gesture Control for Windows
======================================================
Compatible with MediaPipe 0.10+ (Tasks API)

SETUP — run this once before first use:
  pip install mediapipe opencv-python pyautogui
  python gesture_control.py --download-model

GESTURES:
  👆 Index finger only         → Move cursor
  🤏 Pinch (thumb + index)     → Left click
  ✌️  Index + middle fingers    → Scroll
  🖐  Open palm (4+ fingers)   → Freeze cursor

  WINDOW CONTROLS:
  ✊ Fist + swipe UP fast       → Maximize window
  ✊ Fist + swipe DOWN fast     → Minimize window
  ✊ Fist + hold & move         → Drag / move window
  🤏 Pinch + spread out         → Resize window bigger
  🤏 Pinch + squeeze in         → Resize window smaller

Quit: Press Q in the preview window
"""

import sys
import os
import urllib.request
import cv2
import numpy as np
import pyautogui
import ctypes
import ctypes.wintypes
import time
from collections import deque

# ── Model path ────────────────────────────────────────────────────────────────
MODEL_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hand_landmarker.task")
MODEL_URL  = ("https://storage.googleapis.com/mediapipe-models/"
              "hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task")

def download_model():
    if os.path.exists(MODEL_PATH):
        print(f"Model already exists: {MODEL_PATH}")
        return
    print("Downloading hand landmarker model (~9 MB)...")
    urllib.request.urlretrieve(MODEL_URL, MODEL_PATH)
    print(f"Saved to {MODEL_PATH}")

if "--download-model" in sys.argv:
    download_model()
    sys.exit(0)

if not os.path.exists(MODEL_PATH):
    print("Model file not found. Run once with:")
    print("  python gesture_control.py --download-model")
    sys.exit(1)

# ── MediaPipe Tasks imports ────────────────────────────────────────────────────
import mediapipe as mp
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision as mp_vision
from mediapipe.tasks.python.vision import HandLandmarker, HandLandmarkerOptions, RunningMode

# ── Config ────────────────────────────────────────────────────────────────────
CAMERA_INDEX        = 0
FRAME_W, FRAME_H    = 640, 480

# Cursor smoothing — higher = smoother, less jitter, tiny bit more lag
SMOOTHING           = 12       # was 6 — doubled to kill jumpiness

# Pinch — raised so you have to REALLY mean it, won't fire by accident
CLICK_COOLDOWN      = 0.55     # was 0.45 — slightly longer gap between clicks
PINCH_ON            = 0.038    # was 0.055 — tighter: fingers must nearly touch
PINCH_OFF           = 0.060    # was 0.085 — narrower hysteresis band
PINCH_CONFIRM_FRAMES = 3       # NEW: pinch must hold for N frames before firing

# Drag — much longer hold so it doesn't activate mid-swipe
FIST_SWIPE_VEL      = 16
DRAG_HOLD_FRAMES    = 22       # was 10 — ~0.4s at 60fps, feels deliberate
DRAG_DEADZONE       = 12       # NEW: pixels hand must move before drag commits

WINDOW_CMD_COOLDOWN = 0.9
RESIZE_SCALE        = 4.0
# ──────────────────────────────────────────────────────────────────────────────

pyautogui.FAILSAFE = False
pyautogui.PAUSE    = 0
SCREEN_W, SCREEN_H = pyautogui.size()

# ── Win32 window control ──────────────────────────────────────────────────────
user32 = ctypes.windll.user32

def get_foreground_hwnd():
    return user32.GetForegroundWindow()

def get_win_rect(hwnd):
    r = ctypes.wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    return r.left, r.top, r.right - r.left, r.bottom - r.top

def move_win(hwnd, x, y, w, h):
    user32.MoveWindow(hwnd, int(x), int(y), int(w), int(h), True)

def maximize_win(hwnd):
    user32.ShowWindow(hwnd, 3)

def minimize_win(hwnd):
    user32.ShowWindow(hwnd, 6)

def restore_win(hwnd):
    user32.ShowWindow(hwnd, 9)

def is_maximized(hwnd):
    return bool(user32.IsZoomed(hwnd))

# ── Helpers ───────────────────────────────────────────────────────────────────
history_x = deque(maxlen=SMOOTHING)
history_y = deque(maxlen=SMOOTHING)

def smooth(x, y):
    history_x.append(x)
    history_y.append(y)
    return int(np.mean(history_x)), int(np.mean(history_y))

def to_screen(nx, ny):
    sx = int((1.0 - nx) * SCREEN_W)
    sy = int(ny * SCREEN_H)
    return int(np.clip(sx, 0, SCREEN_W - 1)), int(np.clip(sy, 0, SCREEN_H - 1))

def pinch_dist(lm_list):
    dx = lm_list[4].x - lm_list[8].x
    dy = lm_list[4].y - lm_list[8].y
    return float(np.sqrt(dx * dx + dy * dy))

def fingers_up(lm_list, is_right):
    up = []
    up.append(lm_list[4].x < lm_list[3].x if is_right else lm_list[4].x > lm_list[3].x)
    for tip, pip in [(8, 6), (12, 10), (16, 14), (20, 18)]:
        up.append(lm_list[tip].y < lm_list[pip].y)
    return up

def draw_hand(frame, lm_list):
    connections = [
        (0,1),(1,2),(2,3),(3,4),
        (0,5),(5,6),(6,7),(7,8),
        (5,9),(9,10),(10,11),(11,12),
        (9,13),(13,14),(14,15),(15,16),
        (13,17),(17,18),(18,19),(19,20),
        (0,17)
    ]
    h, w = frame.shape[:2]
    pts = [(int((1 - lm.x) * w), int(lm.y * h)) for lm in lm_list]
    for a, b in connections:
        cv2.line(frame, pts[a], pts[b], (60, 180, 100), 2)
    for pt in pts:
        cv2.circle(frame, pt, 4, (0, 255, 160), -1)

def draw_hud(frame, label, color, fingers, flash=""):
    h, w = frame.shape[:2]
    overlay = frame.copy()
    cv2.rectangle(overlay, (0, 0), (w, 52), (10, 12, 20), -1)
    cv2.addWeighted(overlay, 0.78, frame, 0.22, 0, frame)
    cv2.putText(frame, label, (12, 34), cv2.FONT_HERSHEY_SIMPLEX, 0.75, color, 2, cv2.LINE_AA)
    if flash:
        cv2.rectangle(frame, (0, 52), (w, 82), (25, 25, 55), -1)
        cv2.putText(frame, flash, (12, 73), cv2.FONT_HERSHEY_SIMPLEX, 0.62, (100, 220, 255), 2, cv2.LINE_AA)
    dot_labels = ["T", "I", "M", "R", "P"]
    for i, (dl, state) in enumerate(zip(dot_labels, fingers)):
        col = (0, 230, 120) if state else (50, 50, 70)
        cv2.circle(frame, (w - 128 + i * 24, 30), 9, col, -1)
        cv2.putText(frame, dl, (w - 133 + i * 24, 34),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.3, (255, 255, 255), 1)
    cv2.putText(frame, "Q = quit", (w - 80, h - 10),
                cv2.FONT_HERSHEY_SIMPLEX, 0.38, (90, 90, 90), 1)

# ── State ─────────────────────────────────────────────────────────────────────
last_click      = 0
last_win_cmd    = 0
last_scroll_y   = None
scroll_was_on   = False

fist_frames     = 0
fist_prev_wy    = None
vel_buf         = deque(maxlen=5)

drag_on          = False
drag_committed   = False       # True once hand moves past deadzone
drag_win_origin  = None
drag_hand_origin = None

pinch_on         = False
pinch_prev_dist  = None
pinch_frames     = 0           # frames pinch has been continuously held

flash_label      = ""
flash_until      = 0
latest_result    = {"data": None}

def set_flash(msg):
    global flash_label, flash_until
    flash_label = msg
    flash_until = time.time() + 1.3

def on_result(result, output_image, timestamp_ms):
    latest_result["data"] = result

# ── Main ──────────────────────────────────────────────────────────────────────
def run():
    global last_click, last_win_cmd, last_scroll_y, scroll_was_on
    global fist_frames, fist_prev_wy, vel_buf
    global drag_on, drag_committed, drag_win_origin, drag_hand_origin
    global pinch_on, pinch_prev_dist, pinch_frames

    options = HandLandmarkerOptions(
        base_options=mp_python.BaseOptions(model_asset_path=MODEL_PATH),
        running_mode=RunningMode.LIVE_STREAM,
        num_hands=1,
        min_hand_detection_confidence=0.70,
        min_hand_presence_confidence=0.60,
        min_tracking_confidence=0.60,
        result_callback=on_result,
    )

    cap = cv2.VideoCapture(CAMERA_INDEX)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH,  FRAME_W)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, FRAME_H)
    cap.set(cv2.CAP_PROP_FPS, 60)

    print("Running — show your hand. Q to quit.")
    print("Fist swipe UP=maximize  DOWN=minimize  HOLD=drag window")
    print("Pinch spread=resize bigger  squeeze=resize smaller")

    ts = 0
    with HandLandmarker.create_from_options(options) as detector:
        while True:
            ret, frame = cap.read()
            if not ret:
                break

            frame  = cv2.flip(frame, 1)
            rgb    = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            ts    += 1
            detector.detect_async(
                mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), ts
            )

            result  = latest_result["data"]
            now     = time.time()
            label   = "No hand detected"
            color   = (110, 110, 110)
            fingers = [False] * 5

            if result and result.hand_landmarks:
                lm        = result.hand_landmarks[0]
                handedness= result.handedness[0][0].display_name
                is_right  = (handedness == "Right")

                fingers  = fingers_up(lm, is_right)
                n_up     = sum(fingers)
                pdist    = pinch_dist(lm)
                is_fist  = (n_up == 0)

                sx, sy   = to_screen(lm[8].x, lm[8].y)
                smx, smy = smooth(sx, sy)

                # ── FREEZE ────────────────────────────────────────────────
                if n_up >= 4:
                    label       = "FREEZE (open palm)"
                    color       = (80, 80, 255)
                    fist_frames = 0
                    drag_on     = False
                    pinch_on    = False

                # ── SCROLL: index + middle only ───────────────────────────
                elif fingers[1] and fingers[2] and not fingers[3] and not fingers[4]:
                    label = "SCROLL"
                    color = (255, 180, 0)
                    cy = int(lm[8].y * FRAME_H)
                    if last_scroll_y is not None:
                        delta = cy - last_scroll_y
                        if abs(delta) > 2:
                            pyautogui.scroll(-int(delta * 0.5))
                    last_scroll_y = cy
                    scroll_was_on = True
                    pyautogui.moveTo(smx, smy, _pause=False)
                    fist_frames = 0
                    drag_on     = False

                # ── FIST: window drag / swipe ─────────────────────────────
                elif is_fist:
                    fist_frames += 1
                    wy = int(lm[9].y * FRAME_H)

                    if fist_prev_wy is not None:
                        vel_buf.append(wy - fist_prev_wy)
                    fist_prev_wy = wy
                    avg_vel = float(np.mean(vel_buf)) if vel_buf else 0

                    if fist_frames >= DRAG_HOLD_FRAMES:
                        # DRAG MODE — latch origins on first entry
                        if not drag_on:
                            hwnd = get_foreground_hwnd()
                            if is_maximized(hwnd):
                                restore_win(hwnd)
                            drag_win_origin  = get_win_rect(hwnd)
                            drag_hand_origin = (smx, smy)
                            drag_on          = True
                            drag_committed   = False
                            set_flash("DRAG READY — move your fist to drag")

                        if drag_on and drag_win_origin and drag_hand_origin:
                            dx = smx - drag_hand_origin[0]
                            dy = smy - drag_hand_origin[1]
                            dist_moved = (dx*dx + dy*dy) ** 0.5

                            # Only commit once hand moves past deadzone
                            if not drag_committed and dist_moved > DRAG_DEADZONE:
                                drag_committed = True

                            if drag_committed:
                                wx, wy2, ww, wh = drag_win_origin
                                hwnd = get_foreground_hwnd()
                                move_win(hwnd, wx + dx, wy2 + dy, ww, wh)
                                label = "DRAG window"
                                color = (255, 200, 0)
                            else:
                                label = "DRAG READY (move fist to commit)"
                                color = (255, 160, 0)

                    elif avg_vel < -FIST_SWIPE_VEL and now - last_win_cmd > WINDOW_CMD_COOLDOWN:
                        # SWIPE UP → Maximize
                        hwnd = get_foreground_hwnd()
                        maximize_win(hwnd)
                        last_win_cmd = now
                        set_flash("MAXIMIZE")
                        vel_buf.clear()
                        label = "MAXIMIZE"
                        color = (0, 255, 200)

                    elif avg_vel > FIST_SWIPE_VEL and now - last_win_cmd > WINDOW_CMD_COOLDOWN:
                        # SWIPE DOWN → Minimize
                        hwnd = get_foreground_hwnd()
                        minimize_win(hwnd)
                        last_win_cmd = now
                        set_flash("MINIMIZE")
                        vel_buf.clear()
                        label = "MINIMIZE"
                        color = (0, 200, 255)

                    else:
                        label = "FIST  swipe up=max  down=min  hold=drag"
                        color = (200, 100, 255)

                # ── PINCH: click or resize ────────────────────────────────
                elif pdist < PINCH_ON or (pinch_on and pdist < PINCH_OFF):
                    pinch_on    = True
                    pinch_frames += 1
                    color       = (0, 200, 255)

                    # Resize when only thumb+index (others curled)
                    resize_mode = not fingers[2] and not fingers[3] and not fingers[4]

                    if resize_mode and pinch_prev_dist is not None:
                        delta = pdist - pinch_prev_dist
                        if abs(delta) > 0.003:
                            hwnd = get_foreground_hwnd()
                            if is_maximized(hwnd):
                                restore_win(hwnd)
                            rx, ry, rw, rh = get_win_rect(hwnd)
                            change = int(delta * SCREEN_W * RESIZE_SCALE)
                            new_w  = max(300, rw + change)
                            new_h  = max(200, rh + change)
                            move_win(hwnd, rx, ry, new_w, new_h)
                            label = "RESIZE " + (">> bigger" if delta > 0 else "<< smaller")
                    else:
                        # Must hold pinch for PINCH_CONFIRM_FRAMES before click fires
                        if pinch_frames >= PINCH_CONFIRM_FRAMES:
                            label = "PINCH  (click)"
                            pyautogui.moveTo(smx, smy, _pause=False)
                            if now - last_click > CLICK_COOLDOWN:
                                pyautogui.click()
                                last_click = now
                        else:
                            label = f"PINCH  (confirming {pinch_frames}/{PINCH_CONFIRM_FRAMES})"

                    pinch_prev_dist = pdist
                    fist_frames     = 0
                    drag_on         = False

                # ── POINT: move cursor ────────────────────────────────────
                elif fingers[1] and not fingers[2]:
                    label  = "POINT  (move cursor)"
                    color  = (0, 255, 160)
                    pyautogui.moveTo(smx, smy, _pause=False)
                    fist_frames = 0
                    drag_on     = False
                    pinch_on    = False

                else:
                    label  = f"Hand ({n_up} fingers)"
                    color  = (180, 180, 180)
                    pyautogui.moveTo(smx, smy, _pause=False)
                    fist_frames = 0

                # Reset pinch when released
                if pdist >= PINCH_OFF:
                    pinch_on        = False
                    pinch_prev_dist = None
                    pinch_frames    = 0

                # Reset scroll state
                if scroll_was_on and not (fingers[1] and fingers[2] and not fingers[3]):
                    last_scroll_y = None
                    scroll_was_on = False

                # Reset fist state when hand opens
                if not is_fist:
                    fist_frames  = 0
                    fist_prev_wy = None
                    vel_buf.clear()
                    if drag_on:
                        drag_on          = False
                        drag_committed   = False
                        drag_win_origin  = None
                        drag_hand_origin = None

                draw_hand(frame, lm)

            else:
                fist_frames  = 0
                drag_on      = False
                pinch_on     = False
                scroll_was_on= False

            flash_msg = flash_label if now < flash_until else ""
            draw_hud(frame, label, color, fingers, flash_msg)
            cv2.imshow("Gesture Control  |  Q to quit", frame)
            if cv2.waitKey(1) & 0xFF == ord('q'):
                break

    cap.release()
    cv2.destroyAllWindows()
    print("Stopped.")

if __name__ == "__main__":
    run()