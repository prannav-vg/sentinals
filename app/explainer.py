"""Stage 3 of the cascade: a vision-language model (Gemini) explains the event.

Key ideas:
- Multimodal: we send IMAGES (frame strip + snapshot) and TEXT (detector facts) together.
- Grounding: the prompt includes what the detector measured, so the model reasons
  from facts instead of guessing.
- Structured output: we force JSON so code can read the answer reliably.
"""
import json
import time

from google import genai
from google.genai import types

from app.settings import env

PROMPT = """You are a security analyst reviewing CCTV footage for a {place}.
An automated detector flagged an event. Facts measured by the detector:
- rule triggered: {rule}
- zone: {zone}
- reasons: {reasons}
- local time: {time}
- rule-based risk score: {score}/100

Image 1 is a strip of frames from the seconds BEFORE the event (left = oldest).
Image 2 is the snapshot at the moment of the event (red box = the flagged person).

Judge whether this looks like theft, burglary, break-in, or suspicious intent,
versus normal activity (resident, delivery, passer-by). Only describe what is visible.
If the image is too dark or unclear, say so and keep severity at the detector's level.

Reply ONLY with JSON:
{{"suspicious": true/false,
  "severity": "LOW" | "MEDIUM" | "HIGH",
  "summary": "one or two plain sentences, under 40 words",
  "action": "one short recommended action for the owner"}}"""


class GeminiExplainer:
    def __init__(self, model=None, place="home"):
        self.client = genai.Client(api_key=env("GEMINI_API_KEY", required=True))
        self.model = model or env("GEMINI_MODEL", "gemini-2.5-flash")
        self.place = place

    @staticmethod
    def _image(path):
        with open(path, "rb") as f:
            return types.Part.from_bytes(data=f.read(), mime_type="image/jpeg")

    def explain(self, row):
        prompt = PROMPT.format(place=self.place, rule=row.rule, zone=row.zone or "none",
                               reasons=row.reasons, time=f"{row.created_at:%H:%M}", score=row.risk_score)
        parts = []
        if row.strip_path:
            parts.append(self._image(row.strip_path))
        parts += [self._image(row.snapshot_path), prompt]

        t0 = time.time()
        resp = self.client.models.generate_content(
            model=self.model, contents=parts,
            config=types.GenerateContentConfig(response_mime_type="application/json", temperature=0.2))
        latency = time.time() - t0

        data = json.loads(resp.text)
        tokens = getattr(resp.usage_metadata, "total_token_count", None)
        sev = str(data.get("severity", row.severity)).upper()
        return {
            "suspicious": bool(data.get("suspicious", True)),
            "severity": sev if sev in ("LOW", "MEDIUM", "HIGH") else row.severity,
            "summary": str(data.get("summary", ""))[:400],
            "action": str(data.get("action", ""))[:200],
            "latency": latency,
            "tokens": tokens,
        }
