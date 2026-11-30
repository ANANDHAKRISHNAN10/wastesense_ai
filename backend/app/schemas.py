from datetime import datetime, timezone
import re
from typing import Annotated, Literal
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator

WasteCategory = Literal[
    "Biodegradable", "Paper", "Plastic", "Metal", "Glass",
    "E-waste", "Hazardous", "Sanitary", "Other/Unknown"
]

UserRole = Literal["admin", "operator", "viewer"]
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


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


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    email: str | None
    full_name: str
    auth_provider: str
    role: str
    is_active: bool
    created_at: UtcDatetime
    last_login_at: UtcDatetime | None = None


class UserSignupRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=32, pattern=r"^[a-zA-Z0-9_.-]+$")
    email: str = Field(..., min_length=5, max_length=255)
    password: str = Field(..., min_length=6, max_length=128)
    full_name: str = Field(default="", max_length=120)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if not _EMAIL_RE.match(cleaned):
            raise ValueError("Please enter a valid email address")
        return cleaned

    @field_validator("username")
    @classmethod
    def normalize_username(cls, value: str) -> str:
        return value.strip().lower()


class UserLoginRequest(BaseModel):
    identifier: str = Field(..., min_length=1, max_length=255)
    password: str = Field(..., min_length=1, max_length=128)


class FirebaseAuthRequest(BaseModel):
    id_token: str = Field(..., min_length=20)
    full_name: str | None = Field(default=None, max_length=120)
    username: str | None = Field(default=None, min_length=3, max_length=32, pattern=r"^[a-zA-Z0-9_.-]+$")

    @field_validator("username")
    @classmethod
    def normalize_optional_username(cls, value: str | None) -> str | None:
        return value.strip().lower() if value else None


class UserProfileUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=120)
    current_password: str | None = Field(default=None, min_length=1, max_length=128)
    new_password: str | None = Field(default=None, min_length=6, max_length=128)


class AdminUserUpdate(BaseModel):
    role: UserRole | None = None
    is_active: bool | None = None


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse | None = None
