"""Day 5: statistics from the database for your report.  python -m tools.report"""
import pandas as pd

from app.db import engine

df = pd.read_sql("SELECT * FROM events", engine)
if df.empty:
    raise SystemExit("no events yet — run the pipeline first")

print(f"\n===== Sentinel report: {len(df)} events =====\n")
print("Events per rule:\n", df["rule"].value_counts().to_string(), "\n")
print("Rule severity → final severity (after AI):")
print(pd.crosstab(df["severity"], df["final_severity"]).to_string(), "\n")

ai = df[df["ai_suspicious"].notna()]
if len(ai):
    print(f"AI reviewed       : {len(ai)} events")
    print(f"AI said suspicious: {ai['ai_suspicious'].mean():.0%}")
    print(f"AI avg latency    : {ai['ai_latency_s'].mean():.2f} s")
    print(f"AI avg tokens     : {ai['ai_tokens'].mean():.0f} per call")
print(f"Muted (not sent)  : {df['muted'].sum()} of {len(df)}")
sent = df[df["alert_sent"] == True]
if len(sent):
    print(f"Alerts sent       : {len(sent)}  | avg delay event→phone {sent['alert_delay_s'].mean():.2f} s")
errs = df["error"].notna().sum()
print(f"Errors            : {errs}")
