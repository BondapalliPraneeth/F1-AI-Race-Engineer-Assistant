"""Computed artefacts: analyses, predictions, simulations, conversations, reports, models."""
from sqlalchemy import Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, JsonType, TimestampMixin


class AnalysisResult(Base, TimestampMixin):
    __tablename__ = "analysis_results"
    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("sessions.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(40), index=True)  # lap_compare | driver_compare | tyre_deg
    params: Mapped[dict] = mapped_column(JsonType)
    result: Mapped[dict] = mapped_column(JsonType)


class PredictionResult(Base, TimestampMixin):
    __tablename__ = "prediction_results"
    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int | None] = mapped_column(ForeignKey("sessions.id", ondelete="SET NULL"), index=True)
    model_name: Mapped[str] = mapped_column(String(80))
    model_version: Mapped[str] = mapped_column(String(40))
    features: Mapped[dict] = mapped_column(JsonType)
    predicted_lap_time_s: Mapped[float] = mapped_column(Float)
    interval_low_s: Mapped[float | None] = mapped_column(Float)
    interval_high_s: Mapped[float | None] = mapped_column(Float)


class StrategySimulation(Base, TimestampMixin):
    __tablename__ = "strategy_simulations"
    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int | None] = mapped_column(ForeignKey("sessions.id", ondelete="SET NULL"), index=True)
    assumptions: Mapped[dict] = mapped_column(JsonType)
    results: Mapped[dict] = mapped_column(JsonType)


class AIConversation(Base, TimestampMixin):
    __tablename__ = "ai_conversations"
    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int | None] = mapped_column(ForeignKey("sessions.id", ondelete="SET NULL"), index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    mode: Mapped[str] = mapped_column(String(20))  # llm | demo_router


class AIMessage(Base, TimestampMixin):
    __tablename__ = "ai_messages"
    id: Mapped[int] = mapped_column(primary_key=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("ai_conversations.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(12))  # user | assistant
    content: Mapped[str] = mapped_column(Text)
    tool_calls: Mapped[list | None] = mapped_column(JsonType)  # name, args, result for traceability


class EngineeringReport(Base, TimestampMixin):
    __tablename__ = "engineering_reports"
    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int | None] = mapped_column(ForeignKey("sessions.id", ondelete="SET NULL"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(16), default="pending")  # pending | ready | failed
    file_path: Mapped[str | None] = mapped_column(String(500))
    parameters: Mapped[dict | None] = mapped_column(JsonType)


class ModelRegistry(Base, TimestampMixin):
    __tablename__ = "model_registry"
    __table_args__ = (UniqueConstraint("name", "version"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    version: Mapped[str] = mapped_column(String(40))
    artifact_path: Mapped[str] = mapped_column(String(500))
    metrics: Mapped[dict] = mapped_column(JsonType)
    training_data: Mapped[dict] = mapped_column(JsonType)
    n_train: Mapped[int] = mapped_column(Integer)
