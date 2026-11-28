"""Sentinel Week-1 pipeline:  stream → motion gate → YOLO+ByteTrack → zone rules → event snapshots.

Run:  python -m app.main --config config.yaml   [--source samples/test.mp4] [--no-window]
"""
import argparse
import json
import os
import time

import cv2
import yaml

from app.detector import PersonTracker
from app.events import EventSink
from app.motion import MotionGate
from app.rules import RuleEngine
from app.stream import VideoStream
from app.zones import load_zones
from app.db import init_db
from app.worker import AlertWorker


def parse_source(s):
    return int(s) if isinstance(s, str) and s.isdigit() else s


LIVE_PATH = "data/live.jpg"          # latest annotated frame, read by the API's /live stream
RUNTIME_PATH = "data/runtime.json"   # settings changed from the dashboard (e.g. home mode)


def write_live(frame):
    """Atomic write: save to a temp file, then rename, so the API never reads half a JPEG.
    On Windows the rename fails if the API is reading the file at that moment → skip this frame."""
    tmp = LIVE_PATH + ".tmp.jpg"
    cv2.imwrite(tmp, frame, [cv2.IMWRITE_JPEG_QUALITY, 70])
    try:
        os.replace(tmp, LIVE_PATH)
    except PermissionError:
        pass   # file busy (API streaming it, or OneDrive syncing): the next frame comes in 0.25 s


def read_runtime():
    try:
        with open(RUNTIME_PATH) as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--source", help="override camera source")
    ap.add_argument("--no-window", action="store_true")
    args = ap.parse_args()

    cfg = yaml.safe_load(open(args.config))
    cam = cfg["camera"]
    source = parse_source(args.source if args.source is not None else cam["source"])
    show = cfg["display"]["show_window"] and not args.no_window

    stream = VideoStream(source)
    gate = MotionGate(**{k: v for k, v in cfg["motion_gate"].items() if k != "enabled"})
    tracker = PersonTracker(**cfg["detector"])
    zones = load_zones(cfg["zones"])
    rules = RuleEngine(cfg["rules"], zones, cam["id"], cfg.get("home_mode", "away"))
    sink = EventSink(**cfg["events"], fps=cam["process_fps"])

    # ---- Week 2: database + background alert worker ----
    init_db()
    acfg = cfg.get("alerts", {})
    notifier = explainer = None
    if acfg.get("telegram", True):
        from app.notifier import TelegramNotifier
        notifier = TelegramNotifier()
    if acfg.get("genai", True):
        from app.explainer import GeminiExplainer
        explainer = GeminiExplainer(place=acfg.get("place", "home"))
    worker = AlertWorker(notifier, explainer, acfg)
    print(f"[sentinel] telegram={'on' if notifier else 'off'}  genai={'on' if explainer else 'off'}")

    os.makedirs("data", exist_ok=True)
    last_live = last_runtime = 0.0
    interval = 1.0 / cam["process_fps"]
    stats = {"frames": 0, "yolo": 0, "events": 0, "t0": time.time(), "infer_ms": 0.0}
    print(f"[sentinel] camera={cam['id']} source={source}  (q to quit)")

    try:
        while True:
            loop_start = time.time()
            frame, _ = stream.read()
            if frame is None:
                if stream.ended:
                    break
                time.sleep(0.05)
                continue

            w = cam["resize_width"]
            frame = cv2.resize(frame, (w, int(frame.shape[0] * w / frame.shape[1])))
            h = frame.shape[0]
            stats["frames"] += 1
            sink.push_frame(frame)

            tracks = []
            if not cfg["motion_gate"]["enabled"] or gate(frame):
                t = time.time()
                tracks = tracker(frame)
                stats["infer_ms"] += (time.time() - t) * 1000
                stats["yolo"] += 1

            events = rules.update(tracks, w, h)

            vis = frame.copy()
            for z in zones:
                z.draw(vis)
            for tr in tracks:
                x1, y1, x2, y2 = tr.bbox
                cv2.rectangle(vis, (x1, y1), (x2, y2), (0, 255, 0), 2)
                cv2.putText(vis, f"id{tr.track_id} {rules.dwell_of(tr.track_id):.0f}s",
                            (x1, y1 - 6), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 1)
                cv2.circle(vis, tuple(map(int, tr.foot_point)), 4, (255, 0, 255), -1)

            now = time.time()
            if now - last_live > 0.25:                       # ~4 fps to the dashboard
                write_live(vis)
                last_live = now
            if now - last_runtime > 3:                       # pick up dashboard settings
                mode = read_runtime().get("home_mode")
                if mode in ("home", "away", "night") and mode != rules.home_mode:
                    print(f"[sentinel] home mode → {mode}")
                    rules.home_mode = mode
                last_runtime = now

            for ev in events:
                record = sink.save(ev, vis)
                worker.submit(record)          # instant: slow work happens in the worker thread
                stats["events"] += 1

            if show:
                yolo_pct = 100 * stats["yolo"] / max(1, stats["frames"])
                cv2.putText(vis, f"YOLO on {yolo_pct:.0f}% of frames | events {stats['events']}",
                            (10, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
                cv2.imshow("Sentinel", vis)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break

            time.sleep(max(0, interval - (time.time() - loop_start)))
    finally:
        stream.stop()
        print("[sentinel] finishing queued alerts...")
        worker.stop()
        cv2.destroyAllWindows()
        dur = time.time() - stats["t0"]
        print("\n===== run summary =====")
        print(f"duration          : {dur:.1f}s")
        print(f"frames processed  : {stats['frames']}")
        print(f"YOLO invocations  : {stats['yolo']}  (motion gate skipped {gate.skip_ratio:.0%})")
        print(f"avg YOLO latency  : {stats['infer_ms'] / max(1, stats['yolo']):.1f} ms")
        print(f"events            : {stats['events']}  → {sink.log}")


if __name__ == "__main__":
    main()
