"""Sentinel REST API (FastAPI).

Run:   uvicorn api.main:app --reload --port 8000
Docs:  http://localhost:8000/docs   (interactive page to test every endpoint)
"""
import json
import os
import time
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel
from sqlalchemy import func, select

from api.auth import check_credentials, create_token, require_user
from api.telegram_bot import FeedbackListener, save_feedback
from app.db import EventRow, Session, engine, init_db

DATA_DIR = Path("data").resolve()
LIVE_PATH = DATA_DIR / "live.jpg"
RUNTIME_PATH = DATA_DIR / "runtime.json"
listener = FeedbackListener()


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()                 # also adds the new feedback columns to your Week 2 database
    listener.start()
    yield
    listener.stop()


app = FastAPI(title="Sentinel API", version="0.3", lifespan=lifespan)
app.add_middleware(       # allow the React dashboard (another port) to call this API
    CORSMiddleware,
    allow_origins=os.getenv("CORS_ORIGINS", "http://localhost:5173,http://localhost:3000").split(","),
    allow_methods=["*"], allow_headers=["*"],
)


# ---------------------------------------------------------------- helpers
def to_dict(r: EventRow) -> dict:
    def media(path):
        if not path:
            return None
        return f"/media/{Path(path).name}"
    return {
        "id": r.id, "time": r.created_at.isoformat(), "camera_id": r.camera_id,
        "rule": r.rule, "zone": r.zone, "track_id": r.track_id,
        "risk_score": r.risk_score, "severity": r.severity,
        "final_severity": r.final_severity or r.severity,
        "reasons": json.loads(r.reasons or "[]"),
        "snapshot_url": media(r.snapshot_path), "strip_url": media(r.strip_path),
        "ai": None if r.ai_suspicious is None else {
            "suspicious": r.ai_suspicious, "severity": r.ai_severity, "summary": r.ai_summary,
            "action": r.ai_action, "latency_s": r.ai_latency_s, "tokens": r.ai_tokens},
        "muted": r.muted, "alert_sent": r.alert_sent, "alert_delay_s": r.alert_delay_s,
        "feedback": r.feedback, "feedback_source": r.feedback_source, "error": r.error,
    }


# ---------------------------------------------------------------- auth
@app.post("/auth/login", tags=["auth"])
def login(form: OAuth2PasswordRequestForm = Depends()):
    if not check_credentials(form.username, form.password):
        raise HTTPException(401, "wrong username or password")
    return {"access_token": create_token(form.username), "token_type": "bearer"}


@app.get("/health", tags=["system"])
def health():
    live_age = time.time() - LIVE_PATH.stat().st_mtime if LIVE_PATH.exists() else None
    return {"status": "ok", "pipeline_running": live_age is not None and live_age < 5,
            "live_frame_age_s": round(live_age, 1) if live_age else None}


# ---------------------------------------------------------------- events
@app.get("/events", tags=["events"])
def list_events(user: str = Depends(require_user),
                rule: str | None = None, severity: str | None = None, camera_id: str | None = None,
                feedback: str | None = None, days: int | None = Query(None, ge=1),
                limit: int = Query(20, ge=1, le=200), offset: int = Query(0, ge=0)):
    q = select(EventRow)
    if rule:
        q = q.where(EventRow.rule == rule)
    if severity:
        q = q.where(func.coalesce(EventRow.final_severity, EventRow.severity) == severity.upper())
    if camera_id:
        q = q.where(EventRow.camera_id == camera_id)
    if feedback == "none":
        q = q.where(EventRow.feedback.is_(None))
    elif feedback:
        q = q.where(EventRow.feedback == feedback)
    if days:
        q = q.where(EventRow.created_at >= datetime.now() - timedelta(days=days))
    with Session() as s:
        total = s.scalar(select(func.count()).select_from(q.subquery()))
        rows = s.scalars(q.order_by(EventRow.created_at.desc()).limit(limit).offset(offset)).all()
    return {"total": total, "limit": limit, "offset": offset, "items": [to_dict(r) for r in rows]}


@app.get("/events/{event_id}", tags=["events"])
def get_event(event_id: int, user: str = Depends(require_user)):
    with Session() as s:
        row = s.get(EventRow, event_id)
    if not row:
        raise HTTPException(404, "event not found")
    return to_dict(row)


class Feedback(BaseModel):
    label: str   # "correct" | "false_alarm"


@app.post("/events/{event_id}/feedback", tags=["events"])
def give_feedback(event_id: int, body: Feedback, user: str = Depends(require_user)):
    if body.label not in ("correct", "false_alarm"):
        raise HTTPException(400, "label must be 'correct' or 'false_alarm'")
    if not save_feedback(event_id, body.label, "web"):
        raise HTTPException(404, "event not found")
    return {"ok": True, "event_id": event_id, "feedback": body.label}


# ---------------------------------------------------------------- media + live
@app.get("/media/{filename}", tags=["media"])
def media(filename: str, user: str = Depends(require_user)):
    path = (DATA_DIR / "events" / filename).resolve()
    if path.parent != (DATA_DIR / "events").resolve() or not path.exists():   # blocks ../ tricks
        raise HTTPException(404, "file not found")
    return FileResponse(path, media_type="image/jpeg")


@app.get("/live", tags=["media"])
def live(user: str = Depends(require_user)):
    """MJPEG stream: an endless HTTP response of JPEG frames. <img src="/live?token=..."> plays it."""
    def frames():
        last = 0.0
        while True:
            try:
                mtime = LIVE_PATH.stat().st_mtime
                if mtime != last:
                    last = mtime
                    jpg = LIVE_PATH.read_bytes()
                    yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + jpg + b"\r\n"
            except (FileNotFoundError, PermissionError):
                pass
            time.sleep(0.1)
    return StreamingResponse(frames(), media_type="multipart/x-mixed-replace; boundary=frame")


# ---------------------------------------------------------------- settings
class Settings(BaseModel):
    home_mode: str   # "home" | "away" | "night"


@app.get("/settings", tags=["settings"])
def get_settings(user: str = Depends(require_user)):
    try:
        return json.loads(RUNTIME_PATH.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return {"home_mode": None}


@app.put("/settings", tags=["settings"])
def put_settings(body: Settings, user: str = Depends(require_user)):
    if body.home_mode not in ("home", "away", "night"):
        raise HTTPException(400, "home_mode must be home, away or night")
    DATA_DIR.mkdir(exist_ok=True)
    RUNTIME_PATH.write_text(json.dumps({"home_mode": body.home_mode}))
    return {"ok": True, "home_mode": body.home_mode}   # pipeline picks it up within ~3 s


# ---------------------------------------------------------------- analytics
@app.get("/stats", tags=["analytics"])
def stats(user: str = Depends(require_user), days: int = Query(30, ge=1, le=365)):
    since = datetime.now() - timedelta(days=days)
    df = pd.read_sql(select(EventRow).where(EventRow.created_at >= since), engine)
    if df.empty:
        return {"days": days, "total": 0}
    df["final"] = df["final_severity"].fillna(df["severity"])
    df["created_at"] = pd.to_datetime(df["created_at"])
    ai = df[df["ai_suspicious"].notna()]
    fb = df[df["feedback"].notna()]
    sent = df[df["alert_sent"] == True]

    def nz(x):
        return None if pd.isna(x) else round(float(x), 2)

    return {
        "days": days,
        "total": int(len(df)),
        "by_severity": df["final"].value_counts().to_dict(),
        "by_rule": df["rule"].value_counts().to_dict(),
        "by_hour": {int(h): int(c) for h, c in df["created_at"].dt.hour.value_counts().sort_index().items()},
        "by_day": {str(d): int(c) for d, c in df["created_at"].dt.date.value_counts().sort_index().items()},
        "alerts_sent": int(len(sent)),
        "muted": int(df["muted"].sum()),
        "avg_alert_delay_s": nz(sent["alert_delay_s"].mean()) if len(sent) else None,
        "ai_reviewed": int(len(ai)),
        "ai_suspicious_rate": nz(ai["ai_suspicious"].astype(float).mean()) if len(ai) else None,
        "ai_upgraded": int((ai["final"].map({"LOW": 0, "MEDIUM": 1, "HIGH": 2}) >
                            ai["severity"].map({"LOW": 0, "MEDIUM": 1, "HIGH": 2})).sum()),
        "ai_avg_latency_s": nz(ai["ai_latency_s"].mean()) if len(ai) else None,
        "ai_avg_tokens": nz(ai["ai_tokens"].mean()) if len(ai) else None,
        "feedback_count": int(len(fb)),
        "false_alarm_rate": nz((fb["feedback"] == "false_alarm").mean()) if len(fb) else None,
        "errors": int(df["error"].notna().sum()),
    }
