"""Saves event snapshots + metadata. Week 2 swaps the JSONL log for Postgres + Telegram."""
import json
from collections import deque
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

import cv2


class EventSink:
    def __init__(self, output_dir, save_clip_frames=True, buffer_seconds=3, fps=8):
        self.dir = Path(output_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.log = self.dir / "events.jsonl"
        self.save_clip = save_clip_frames
        self.buffer = deque(maxlen=max(1, int(buffer_seconds * fps)))

    def push_frame(self, frame):
        self.buffer.append(frame)

    def save(self, event, annotated_frame):
        stamp = datetime.fromtimestamp(event.ts).strftime("%Y%m%d_%H%M%S_%f")[:-3]
        base = f"{stamp}_{event.rule}_t{event.track_id}"
        snap = annotated_frame.copy()
        x1, y1, x2, y2 = event.bbox
        cv2.rectangle(snap, (x1, y1), (x2, y2), (0, 0, 255), 3)
        cv2.putText(snap, f"{event.severity} {event.rule} ({event.risk_score})", (x1, max(20, y1 - 10)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
        snap_path = self.dir / f"{base}.jpg"
        cv2.imwrite(str(snap_path), snap)

        clip_path = None
        if self.save_clip and self.buffer:
            # contact sheet of pre-event frames: cheap "clip" the VLM can read in Week 2
            frames = list(self.buffer)[:: max(1, len(self.buffer) // 6)][:6]
            h = 180
            tiles = [cv2.resize(f, (int(f.shape[1] * h / f.shape[0]), h)) for f in frames]
            clip_path = self.dir / f"{base}_strip.jpg"
            cv2.imwrite(str(clip_path), cv2.hconcat(tiles))

        record = asdict(event) | {"snapshot": str(snap_path),
                                  "strip": str(clip_path) if clip_path else None,
                                  "time": datetime.fromtimestamp(event.ts).isoformat()}
        with self.log.open("a") as f:
            f.write(json.dumps(record) + "\n")
        print(f"[EVENT] {record['time']} {event.severity:6} {event.rule:15} "
              f"track={event.track_id} zone={event.zone} score={event.risk_score} → {snap_path.name}")
        return record
