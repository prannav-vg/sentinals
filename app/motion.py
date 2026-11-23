"""Stage 0 of the cascade: a cheap motion gate.

YOLO only runs when pixels actually change. On a quiet camera this skips
most frames — log `gate_skip_ratio` to show the cost saving in your report.
"""
import time

import cv2


class MotionGate:
    def __init__(self, min_area_ratio=0.004, keep_awake_sec=3.0):
        self.bg = cv2.createBackgroundSubtractorMOG2(history=300, varThreshold=25, detectShadows=True)
        self.min_area_ratio = min_area_ratio
        self.keep_awake_sec = keep_awake_sec
        self._last_motion = 0.0
        self.checked = 0
        self.passed = 0

    def __call__(self, frame) -> bool:
        self.checked += 1
        small = cv2.resize(frame, (320, int(320 * frame.shape[0] / frame.shape[1])))
        mask = self.bg.apply(small)
        _, mask = cv2.threshold(mask, 200, 255, cv2.THRESH_BINARY)   # drop shadows (127)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, None, iterations=2)
        ratio = cv2.countNonZero(mask) / mask.size
        now = time.time()
        if ratio >= self.min_area_ratio:
            self._last_motion = now
        awake = (now - self._last_motion) < self.keep_awake_sec
        self.passed += awake
        return awake

    @property
    def skip_ratio(self):
        return 0.0 if not self.checked else 1 - self.passed / self.checked
