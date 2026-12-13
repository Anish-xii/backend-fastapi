from datetime import datetime, date, UTC
from sqlalchemy import String, DateTime, ForeignKey, Integer, Boolean, Date, Float
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base


def utc_now() -> datetime:
    """Helper to generate timezone-aware UTC timestamps."""
    return datetime.now(UTC)


class User(Base):
    """Registered user account."""
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    # Deleting a user automatically deletes all of their monitors
    monitors: Mapped[list["Monitor"]] = relationship(back_populates="user", cascade="all, delete-orphan")


class Monitor(Base):
    """A target URL configured by a user for uptime and SSL tracking."""
    __tablename__ = "monitors"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)

    # Target configuration
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    url: Mapped[str] = mapped_column(String(1024), nullable=False)
    expected_status: Mapped[int] = mapped_column(Integer, default=200)
    check_interval_mins: Mapped[int] = mapped_column(Integer, default=1)

    # Live state & scheduling (updated by the background worker)
    current_status: Mapped[str] = mapped_column(String(20), default="UP")  # "UP" or "DOWN"
    ssl_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    next_check_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    # Relationships
    user: Mapped["User"] = relationship(back_populates="monitors")
    checks: Mapped[list["Check"]] = relationship(back_populates="monitor", cascade="all, delete-orphan")
    incidents: Mapped[list["Incident"]] = relationship(back_populates="monitor", cascade="all, delete-orphan")
    daily_stats: Mapped[list["DailyStat"]] = relationship(back_populates="monitor", cascade="all, delete-orphan")


class Check(Base):
    """Individual ping result recorded each time the worker checks a monitor."""
    __tablename__ = "checks"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    monitor_id: Mapped[int] = mapped_column(ForeignKey("monitors.id", ondelete="CASCADE"), index=True)

    is_up: Mapped[bool] = mapped_column(Boolean, nullable=False)
    status_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    response_time_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_message: Mapped[str | None] = mapped_column(String(255), nullable=True)
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    monitor: Mapped["Monitor"] = relationship(back_populates="checks")


class Incident(Base):
    """Downtime window opened when a monitor flips from UP to DOWN, and closed when it recovers."""
    __tablename__ = "incidents"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    monitor_id: Mapped[int] = mapped_column(ForeignKey("monitors.id", ondelete="CASCADE"), index=True)

    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)  # None = still down
    cause: Mapped[str] = mapped_column(String(255), nullable=False)

    monitor: Mapped["Monitor"] = relationship(back_populates="incidents")


class DailyStat(Base):
    """Daily rollup summary created before raw Check logs older than 7 days are purged."""
    __tablename__ = "daily_stats"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    monitor_id: Mapped[int] = mapped_column(ForeignKey("monitors.id", ondelete="CASCADE"), index=True)

    date: Mapped[date] = mapped_column(Date, nullable=False)
    uptime_percentage: Mapped[float] = mapped_column(Float, nullable=False)
    average_response_time_ms: Mapped[float] = mapped_column(Float, nullable=False)

    monitor: Mapped["Monitor"] = relationship(back_populates="daily_stats")