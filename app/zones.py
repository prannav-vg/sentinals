"""Polygon zones defined in normalised coordinates."""
from dataclasses import dataclass

import cv2
import numpy as np

COLORS = {"restricted": (0, 0, 255), "watch": (0, 200, 255)}


@dataclass
class Zone:
    name: str
    type: str
    polygon_norm: list

    def pixels(self, w, h):
        return np.array([[int(x * w), int(y * h)] for x, y in self.polygon_norm], np.int32)

    def contains(self, point, w, h) -> bool:
        return cv2.pointPolygonTest(self.pixels(w, h), (float(point[0]), float(point[1])), False) >= 0

    def draw(self, frame):
        h, w = frame.shape[:2]
        pts = self.pixels(w, h)
        color = COLORS.get(self.type, (255, 255, 255))
        overlay = frame.copy()
        cv2.fillPoly(overlay, [pts], color)
        cv2.addWeighted(overlay, 0.15, frame, 0.85, 0, frame)
        cv2.polylines(frame, [pts], True, color, 2)
        cv2.putText(frame, f"{self.name} ({self.type})", tuple(pts[0]),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1)


def load_zones(cfg) -> list[Zone]:
    return [Zone(z["name"], z.get("type", "watch"), z["polygon"]) for z in cfg]
