import platform
import threading
import time
from typing import Optional, Tuple
import cv2
import numpy as np


class CameraStream:
    """Threaded camera reader supporting USB webcams (Windows/Linux) and Raspberry Pi Camera."""

    def __init__(
        self,
        source_type: str = "usb",
        camera_index: int = 0,
        width: int = 1280,
        height: int = 720,
        fps: int = 30,
    ):
        self.source_type = source_type.lower()
        self.camera_index = camera_index
        self.width = width
        self.height = height
        self.fps = fps

        self._cap = None
        self._picam2 = None
        self._frame: Optional[np.ndarray] = None
        self._lock = threading.Lock()
        self._running = False
        self._thread: Optional[threading.Thread] = None

    def start(self) -> "CameraStream":
        if self.source_type == "picam":
            self._init_picam()
        else:
            self._init_usb()

        self._running = True
        self._thread = threading.Thread(target=self._update_loop, daemon=True)
        self._thread.start()

        # Wait briefly for the first valid frame
        deadline = time.time() + 3.0
        while self._frame is None and time.time() < deadline:
            time.sleep(0.05)

        if self._frame is None:
            self.stop()
            raise RuntimeError("Camera initialized, but no frames were received.")
        return self

    def _init_usb(self):
        # Use DirectShow on Windows for faster startup and reliable MJPG negotiation
        backend = cv2.CAP_DSHOW if platform.system() == "Windows" else cv2.CAP_ANY
        cap = cv2.VideoCapture(self.camera_index, backend)
        if not cap.isOpened():
            raise RuntimeError(f"Unable to open USB camera at index {self.camera_index}.")

        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
        cap.set(cv2.CAP_PROP_FPS, self.fps)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        self._cap = cap

    def _init_picam(self):
        try:
            from picamera2 import Picamera2
        except ImportError as exc:
            raise RuntimeError(
                "Picamera2 is not installed. Use --source usb on Windows, or install python3-picamera2 on Raspberry Pi."
            ) from exc

        picam2 = Picamera2()
        config = picam2.create_video_configuration(
            main={"size": (self.width, self.height), "format": "RGB888"}
        )
        picam2.configure(config)
        picam2.start()
        self._picam2 = picam2

    def _update_loop(self):
        consecutive_failures = 0
        while self._running:
            try:
                if self.source_type == "picam":
                    frame = self._picam2.capture_array()
                    ret = frame is not None
                else:
                    ret, frame = self._cap.read()

                if ret and frame is not None:
                    consecutive_failures = 0
                    with self._lock:
                        self._frame = frame
                else:
                    consecutive_failures += 1
                    time.sleep(0.05)
                    if consecutive_failures >= 30 and self.source_type == "usb":
                        print("[WARN] USB camera stalled. Attempting reconnect...")
                        self._cap.release()
                        time.sleep(1.0)
                        self._init_usb()
                        consecutive_failures = 0
            except Exception as exc:
                print(f"[ERROR] Camera capture exception: {exc}")
                time.sleep(0.2)

    def read(self) -> Tuple[bool, Optional[np.ndarray]]:
        with self._lock:
            if self._frame is None:
                return False, None
            return True, self._frame.copy()

    def stop(self):
        self._running = False
        if self._thread is not None:
            self._thread.join(timeout=2.0)
        if self._cap is not None:
            self._cap.release()
        if self._picam2 is not None:
            self._picam2.stop()