"""Rule engine: turns tracks + zones + time into events with a simple risk score.

Week 1 = transparent rules. Later weeks replace/augment the score with
a learned behaviour model and XGBoost risk fusion — keep the same Event interface.
"""
import time
from dataclasses import dataclass, field
from datetime import datetime

MODE_MULT = {"home": 0.6, "night": 1.0, "away": 1.3}
BASE_SCORE = {"intrusion": 60, "loitering": 45, "night_presence": 35}


@dataclass
class TrackState:
    first_seen: float
    last_seen: float
    zone_enter: dict = field(default_factory=dict)    # zone -> enter time
    zone_frames: dict = field(default_factory=dict)   # zone -> consecutive frames inside
    path: list = field(default_factory=list)          # recent foot points


@dataclass
class Event:
    rule: str
    camera_id: str
    track_id: int
    zone: str | None
    risk_score: int
    severity: str
    reasons: list
    ts: float
    bbox: tuple


def _in_window(start: str, end: str, now: datetime) -> bool:
    s = datetime.strptime(start, "%H:%M").time()
    e = datetime.strptime(end, "%H:%M").time()
    t = now.time()
    return (s <= t <= e) if s <= e else (t >= s or t <= e)   # handles overnight window


def _severity(score):
    return "HIGH" if score >= 70 else "MEDIUM" if score >= 45 else "LOW"


class RuleEngine:
    def __init__(self, cfg, zones, camera_id, home_mode="away"):
        self.cfg, self.zones, self.camera_id = cfg, zones, camera_id
        self.home_mode = home_mode
        self.state: dict[int, TrackState] = {}
        self._last_fired: dict[tuple, float] = {}

    def _cooldown_ok(self, key, now):
        if now - self._last_fired.get(key, 0) < self.cfg["cooldown_seconds"]:
            return False
        self._last_fired[key] = now
        return True

    def _make(self, rule, t, zone, extra_reasons, now, is_night):
        score = BASE_SCORE[rule]
        reasons = list(extra_reasons)
        if is_night and rule != "night_presence":
            score += 15
            reasons.append("night time")
        score = min(100, int(score * MODE_MULT.get(self.home_mode, 1.0)))
        reasons.append(f"home mode: {self.home_mode}")
        return Event(rule, self.camera_id, t.track_id, zone, score, _severity(score),
                     reasons, now, t.bbox)

    def update(self, tracks, frame_w, frame_h) -> list[Event]:
        now = time.time()
        is_night = self.cfg["night_presence"]["enabled"] and _in_window(
            self.cfg["night_presence"]["start"], self.cfg["night_presence"]["end"], datetime.now())
        events, seen = [], set()

        for t in tracks:
            seen.add(t.track_id)
            st = self.state.setdefault(t.track_id, TrackState(now, now))
            st.last_seen = now
            st.path = (st.path + [t.foot_point])[-50:]

            # Night presence: once per camera per cooldown, and only for tracks seen >= 5 frames
            if is_night and len(st.path) >= 5 and self._cooldown_ok(("camera", "night"), now):
                events.append(self._make("night_presence", t, None, ["person visible at night"], now, True))

            for z in self.zones:
                inside = z.contains(t.foot_point, frame_w, frame_h)
                if not inside:
                    st.zone_enter.pop(z.name, None)
                    st.zone_frames[z.name] = 0
                    continue
                st.zone_enter.setdefault(z.name, now)
                st.zone_frames[z.name] = st.zone_frames.get(z.name, 0) + 1
                dwell = now - st.zone_enter[z.name]

                r = self.cfg["intrusion"]
                if (r["enabled"] and z.type in r["zone_types"]
                        and st.zone_frames[z.name] >= r["min_frames_inside"]
                        and self._cooldown_ok((t.track_id, "intrusion", z.name), now)):
                    events.append(self._make("intrusion", t, z.name,
                                             [f"entered restricted zone '{z.name}'"], now, is_night))

                r = self.cfg["loitering"]
                if (r["enabled"] and dwell >= r["dwell_seconds"]
                        and self._cooldown_ok((t.track_id, "loiter", z.name), now)):
                    events.append(self._make("loitering", t, z.name,
                                             [f"stayed {dwell:.0f}s in '{z.name}'"], now, is_night))

        # forget tracks gone for > 10 s
        for tid in [k for k, v in self.state.items() if k not in seen and now - v.last_seen > 10]:
            del self.state[tid]
        return events

    def dwell_of(self, track_id):
        st = self.state.get(track_id)
        if not st or not st.zone_enter:
            return 0.0
        return time.time() - min(st.zone_enter.values())
