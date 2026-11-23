"""Stage 1: person detection + multi-object tracking (YOLO + ByteTrack)."""
from dataclasses import dataclass

from ultralytics import YOLO

PERSON = 0  # COCO class id


@dataclass
class Track:
    track_id: int
    bbox: tuple          # x1, y1, x2, y2 (pixels)
    conf: float

    @property
    def foot_point(self):
        """Bottom-centre of the box = where the person stands. Better than box centre for zones."""
        x1, _, x2, y2 = self.bbox
        return ((x1 + x2) / 2, y2)


class PersonTracker:
    def __init__(self, model="yolov8n.pt", conf=0.4, device="cpu", tracker="bytetrack.yaml"):
        self.model = YOLO(model)
        self.conf, self.device, self.tracker = conf, device, tracker

    def __call__(self, frame) -> list[Track]:
        res = self.model.track(frame, persist=True, classes=[PERSON], conf=self.conf,
                               device=self.device, tracker=self.tracker, verbose=False)[0]
        if res.boxes is None or res.boxes.id is None:
            return []
        out = []
        for box, tid, c in zip(res.boxes.xyxy.cpu().numpy(),
                               res.boxes.id.int().cpu().tolist(),
                               res.boxes.conf.cpu().tolist()):
            out.append(Track(tid, tuple(map(int, box)), float(c)))
        return out
