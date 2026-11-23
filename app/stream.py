"""Threaded video reader with auto-reconnect.

Always returns the *latest* frame, so slow inference never builds up lag
(a classic CCTV pitfall: reading frames sequentially makes you fall minutes behind).
"""
import threading
import time

import cv2


class VideoStream:
    def __init__(self, source, reconnect_delay: float = 2.0):
        self.source = source
        self.reconnect_delay = reconnect_delay
        self.is_file = isinstance(source, str) and not source.startswith(("rtsp", "http"))
        self._frame = None
        self._ts = 0.0
        self._lock = threading.Lock()
        self._stopped = False
        self._ended = False
        self.cap = None
        self._open()
        self._thread = threading.Thread(target=self._reader, daemon=True)
        self._thread.start()

    def _open(self):
        self.cap = cv2.VideoCapture(self.source)
        self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        self.file_fps = self.cap.get(cv2.CAP_PROP_FPS) or 25

    def _reader(self):
        while not self._stopped:
            ok, frame = self.cap.read()
            if not ok:
                if self.is_file:
                    self._ended = True
                    return
                print(f"[stream] lost {self.source}, reconnecting...")
                self.cap.release()
                time.sleep(self.reconnect_delay)
                self._open()
                continue
            with self._lock:
                self._frame, self._ts = frame, time.time()
            if self.is_file:                     # play files at real speed
                time.sleep(1.0 / self.file_fps)

    def read(self):
        with self._lock:
            return (None, 0.0) if self._frame is None else (self._frame.copy(), self._ts)

    @property
    def ended(self):
        return self._ended

    def stop(self):
        self._stopped = True
        self._thread.join(timeout=2)
        self.cap.release()
