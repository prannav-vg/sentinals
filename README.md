# Sentinel — Week 1: Detection, Tracking & Zone Rules

```
camera ──► motion gate (Stage 0) ──► YOLOv8 + ByteTrack (Stage 1) ──► rule engine ──► snapshots + events.jsonl
```

## Setup
```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```
The first run downloads `yolov8n.pt` (~6 MB) automatically.

## Run
```bash
python -m app.main                               # webcam (source: 0 in config.yaml)
python -m app.main --source samples/test.mp4     # a video file
python -m app.main --source "http://192.168.1.5:8080/video"   # phone with "IP Webcam" app
python -m app.main --source "rtsp://user:pass@192.168.1.10:554/stream1"  # real CCTV
```

## Define your zones
```bash
python -m tools.draw_zones --source 0
```
Click points, press `n` to finish each zone, `q` to quit → paste the printed YAML into `config.yaml`.

## Rules implemented
| Rule | Triggers when | Base score |
|---|---|---|
| intrusion | a person's feet are inside a `restricted` zone for ≥ N frames | 60 |
| loitering | a person stays in any zone ≥ `dwell_seconds` | 45 |
| night_presence | any person visible inside the night window | 35 |

Score modifiers: +15 at night; × home mode (home 0.6 / night 1.0 / away 1.3). Severity: ≥70 HIGH, ≥45 MEDIUM.
A per-(track, rule) cooldown prevents alert spam.

## Output
`data/events/` → annotated snapshot `.jpg`, pre-event frame strip `_strip.jpg`, and `events.jsonl`.
The end-of-run summary prints **% of frames skipped by the motion gate** and **avg YOLO latency** — record these; they're your first cascade-efficiency numbers.

## Test it
1. Draw a `restricted` zone around a door/chair. Walk into it → `intrusion` event.
2. Set `dwell_seconds: 10`, stand in a zone → `loitering` event.
3. Set the night window to include the current time → `night_presence` event.
4. Run on UCF-Crime "Burglary"/"Stealing" clips for realistic tests.

## Design notes (interview talking points)
- **Latest-frame threaded reader**: inference never lags behind the live feed; auto-reconnects RTSP.
- **Foot-point zone test** instead of box centre → correct with perspective camera angles.
- **Normalised zone coords** → zones survive resolution changes.
- **Motion gate** → YOLO runs only on frames with motion; the first stage of the cost-aware cascade.
- `Event` interface is stable: Week 2 adds Postgres + Telegram + VLM explanations without touching detection.

## Licensing note
Ultralytics YOLO is AGPL-3.0. Fine for learning/open source; for a closed commercial product, buy their licence or swap to an Apache-2.0 detector (RT-DETR / YOLOX).
