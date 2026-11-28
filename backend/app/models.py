from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base


class AdminUser(Base):
    __tablename__ = "admin_users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class BinStatus(Base):
    __tablename__ = "bin_status"

    bin_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    category_name: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    fill_level_pct: Mapped[float] = mapped_column(Float, default=0.0)
    is_full: Mapped[bool] = mapped_column(Boolean, default=False)
    item_count: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


class WasteEvent(Base):
    __tablename__ = "waste_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    object_name: Mapped[str] = mapped_column(String(100), nullable=False)
    category: Mapped[str] = mapped_column(String(50), index=True, nullable=False)
    confidence_score: Mapped[float] = mapped_column(Float, nullable=False)
    destination_bin_id: Mapped[int] = mapped_column(ForeignKey("bin_status.bin_id"), nullable=False)
    sorting_success: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    failure_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_uncertain: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    image_path: Mapped[str | None] = mapped_column(String(255), nullable=True)
    reviewed: Mapped[bool] = mapped_column(Boolean, default=False)
    corrected_category: Mapped[str | None] = mapped_column(String(50), nullable=True)
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True
    )