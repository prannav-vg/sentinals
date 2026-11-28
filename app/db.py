"""Database layer (SQLAlchemy ORM).

SQLite = a whole database in one file (data/sentinel.db). No server to install.
Moving to PostgreSQL in the cloud later = change DATABASE_URL only.
"""
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, Integer, String, Text, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

from app.settings import env


class Base(DeclarativeBase):
    pass


class EventRow(Base):
    """One row per event = one line of the old events.jsonl, plus AI + alert results."""
    __tablename__ = "events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    camera_id: Mapped[str] = mapped_column(String(64))
    rule: Mapped[str] = mapped_column(String(32))
    zone: Mapped[str | None] = mapped_column(String(64), nullable=True)
    track_id: Mapped[int] = mapped_column(Integer)
    risk_score: Mapped[int] = mapped_column(Integer)          # rule engine score
    severity: Mapped[str] = mapped_column(String(8))           # rule engine severity
    reasons: Mapped[str] = mapped_column(Text)
    snapshot_path: Mapped[str] = mapped_column(Text)
    strip_path: Mapped[str | None] = mapped_column(Text, nullable=True)

    # --- filled by the worker (Stage 3 = GenAI) ---
    ai_suspicious: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    ai_severity: Mapped[str | None] = mapped_column(String(8), nullable=True)
    ai_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    ai_action: Mapped[str | None] = mapped_column(Text, nullable=True)
    ai_latency_s: Mapped[float | None] = mapped_column(Float, nullable=True)
    ai_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    final_severity: Mapped[str | None] = mapped_column(String(8), nullable=True)
    muted: Mapped[bool] = mapped_column(Boolean, default=False)

    # --- alert delivery ---
    alert_sent: Mapped[bool] = mapped_column(Boolean, default=False)
    alert_delay_s: Mapped[float | None] = mapped_column(Float, nullable=True)  # event → phone
    error: Mapped[str | None] = mapped_column(Text, nullable=True)

    # --- Week 3: human feedback (training labels for later ML) ---
    feedback: Mapped[str | None] = mapped_column(String(16), nullable=True)   # "correct" | "false_alarm"
    feedback_source: Mapped[str | None] = mapped_column(String(16), nullable=True)  # "web" | "telegram"
    feedback_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


engine = create_engine(env("DATABASE_URL", "sqlite:///data/sentinel.db"))
Session = sessionmaker(engine, expire_on_commit=False)


NEW_COLUMNS = {"feedback": "VARCHAR(16)", "feedback_source": "VARCHAR(16)", "feedback_at": "DATETIME"}


def init_db():
    """Create the table if missing, and add new columns to an existing Week 2 database
    (a tiny hand-written 'migration'; real projects use Alembic for this)."""
    import os
    from sqlalchemy import inspect, text
    os.makedirs("data", exist_ok=True)
    Base.metadata.create_all(engine)
    existing = {c["name"] for c in inspect(engine).get_columns("events")}
    with engine.begin() as conn:
        for name, sqltype in NEW_COLUMNS.items():
            if name not in existing:
                conn.execute(text(f"ALTER TABLE events ADD COLUMN {name} {sqltype}"))
                print(f"[db] added column {name}")
