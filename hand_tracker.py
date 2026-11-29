from __future__ import annotations

import platform
import sys
import threading
import time
from dataclasses import dataclass
from typing import Optional, Tuple

import cv2
import mediapipe as mp


def _preferred_backend() -> int:
    if sys.platform == "darwin":
        return cv2.CAP_AVFOUNDATION
    if platform.system() == "Windows":
        return cv2.CAP_DSHOW
    return cv2.CAP_ANY


@dataclass
class HandState:
    x: float = 0.5
    y: float = 0.5
    detected: bool = False
    fps: float = 0.0
    frame_bgr: Optional["cv2.Mat"] = None


class HandTracker:
    def __init__(
        self,
        cam_index: int = 0,
        cap_width: int = 640,
        cap_height: int = 480,
        cap_fps: int = 60,
        model_complexity: int = 0,
        min_detection_confidence: float = 0.5,
        min_tracking_confidence: float = 0.4,
        keep_preview: bool = True,
        verbose: bool = True,
    ) -> None:
        self.cam_index = cam_index
        self.cap_width = cap_width
        self.cap_height = cap_height
        self.cap_fps = cap_fps
        self.model_complexity = model_complexity
        self.min_detection_confidence = min_detection_confidence
        self.min_tracking_confidence = min_tracking_confidence
        self.keep_preview = keep_preview
        self.verbose = verbose

        self._state = HandState()
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def start(self) -> "HandTracker":
        if self._thread is not None:
            return self
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, name="HandTracker", daemon=True)
        self._thread.start()
        return self

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None

    def position(self) -> Tuple[float, float, bool]:
        with self._lock:
            return self._state.x, self._state.y, self._state.detected

    def snapshot(self) -> HandState:
        with self._lock:
            return HandState(
                x=self._state.x,
                y=self._state.y,
                detected=self._state.detected,
                fps=self._state.fps,
                frame_bgr=self._state.frame_bgr,
            )

    def _open_capture(self) -> cv2.VideoCapture:
        backend = _preferred_backend()
        cap = cv2.VideoCapture(self.cam_index, backend)
        if not cap.isOpened():
            cap = cv2.VideoCapture(self.cam_index)
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.cap_width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.cap_height)
        cap.set(cv2.CAP_PROP_FPS, self.cap_fps)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        if self.verbose:
            print(
                f"[HandTracker] camera opened: {int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))}"
                f"x{int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))} "
                f"@ {cap.get(cv2.CAP_PROP_FPS):.0f}fps  backend={cap.getBackendName()}"
            )
        return cap

    def _run(self) -> None:
        cap = self._open_capture()
        if not cap.isOpened():
            print("[HandTracker] ERROR: could not open camera", self.cam_index)
            return

        mp_hands = mp.solutions.hands
        mp_draw = mp.solutions.drawing_utils

        last_t = time.time()
        ema_fps = 0.0
        prev_detected = None
        frames_seen = 0
        first_detect_logged = False

        with mp_hands.Hands(
            model_complexity=self.model_complexity,
            max_num_hands=1,
            min_detection_confidence=self.min_detection_confidence,
            min_tracking_confidence=self.min_tracking_confidence,
        ) as hands:
            while not self._stop_event.is_set():
                ok, frame = cap.read()
                if not ok or frame is None:
                    time.sleep(0.005)
                    continue
                frames_seen += 1
                if self.verbose and frames_seen == 1:
                    print(f"[HandTracker] first frame received: shape={frame.shape}")

                frame = cv2.flip(frame, 1)

                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                rgb.flags.writeable = False
                results = hands.process(rgb)

                detected = False
                nx, ny = 0.5, 0.5
                if results.multi_hand_landmarks:
                    lm = results.multi_hand_landmarks[0]
                    p = lm.landmark[9]
                    nx = float(min(max(p.x, 0.0), 1.0))
                    ny = float(min(max(p.y, 0.0), 1.0))
                    detected = True
                    if not first_detect_logged and self.verbose:
                        print(f"[HandTracker] first hand detection at nx={nx:.2f} ny={ny:.2f}")
                        first_detect_logged = True
                    if self.keep_preview:
                        mp_draw.draw_landmarks(frame, lm, mp_hands.HAND_CONNECTIONS)

                if self.verbose and prev_detected is not None and detected != prev_detected:
                    print(f"[HandTracker] hand {'DETECTED' if detected else 'lost'}")
                prev_detected = detected

                now = time.time()
                dt = now - last_t
                last_t = now
                if dt > 0:
                    inst = 1.0 / dt
                    ema_fps = inst if ema_fps == 0 else (ema_fps * 0.9 + inst * 0.1)

                if self.keep_preview:
                    cv2.putText(
                        frame, f"Cam {ema_fps:5.1f} FPS  hand={'Y' if detected else 'N'}",
                        (10, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2,
                    )

                with self._lock:
                    self._state.x = nx
                    self._state.y = ny
                    self._state.detected = detected
                    self._state.fps = ema_fps
                    self._state.frame_bgr = frame if self.keep_preview else None

        cap.release()


if __name__ == "__main__":
    t = HandTracker(keep_preview=True).start()
    try:
        while True:
            snap = t.snapshot()
            if snap.frame_bgr is not None:
                cv2.imshow("HandTracker test (q to quit)", snap.frame_bgr)
            if cv2.waitKey(1) & 0xFF == ord("q"):
                break
    finally:
        t.stop()
        cv2.destroyAllWindows()
