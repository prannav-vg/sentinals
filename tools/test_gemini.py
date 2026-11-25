"""Day 3 check: asks Gemini to explain an image you already saved.

python -m tools.test_gemini data/events/<some_snapshot>.jpg
"""
import sys
from datetime import datetime
from types import SimpleNamespace

from app.explainer import GeminiExplainer

if len(sys.argv) < 2:
    raise SystemExit("usage: python -m tools.test_gemini <path-to-snapshot.jpg>")

fake = SimpleNamespace(rule="intrusion", zone="entrance", reasons='["entered restricted zone"]',
                       created_at=datetime.now(), risk_score=80, severity="HIGH",
                       snapshot_path=sys.argv[1], strip_path=None)
print(GeminiExplainer().explain(fake))
