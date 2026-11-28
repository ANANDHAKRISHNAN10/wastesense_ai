from datetime import datetime, timezone
from typing import Annotated, Literal
from pydantic import AfterValidator, BaseModel, ConfigDict, Field

WasteCategory = Literal[
    "Biodegradable", "Paper", "Plastic", "Metal", "Glass",
    "E-waste", "Hazardous", "Sanitary", "Other/Unknown"
]


def _ensure_utc(dt: datetime) -> datetime:
    """Ensure SQLite naive datetimes are tagged as UTC before JSON serialization."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


UtcDatetime = Annotated[datetime, AfterValidator(_ensure_utc)]


class DetectionCreate(BaseModel):
    object_name: str = Field(..., min_length=1, max_length=100)
    category: WasteCategory
    confidence_score: float = Field(..., ge=0.0, le=1.0)
    destination_bin_id: int = Field(..., ge=1, le=9)
    sorting_success: bool = True
    failure_reason: str | None = Field(default=None, max_length=255)
    is_uncertain: bool = False


class DetectionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    object_name: str
    category: str
    confidence_score: float
    destination_bin_id: int
    sorting_success: bool
    failure_reason: str | None
    is_uncertain: bool
    image_path: str | None
    reviewed: bool
    corrected_category: str | None
    timestamp: UtcDatetime


class BinSensorUpdate(BaseModel):
    fill_level_pct: float = Field(..., ge=0.0, le=100.0)


class BinStatusResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    bin_id: int
    category_name: str
    fill_level_pct: float
    is_full: bool
    item_count: int
    updated_at: UtcDatetime


class ReviewCorrection(BaseModel):
    corrected_category: WasteCategory


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
