from datetime import datetime
from pydantic import BaseModel, ConfigDict, EmailStr, HttpUrl, Field


# ==========================================
# AUTHENTICATION SCHEMAS
# ==========================================

class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=6, description="Must be at least 6 characters")


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: EmailStr
    created_at: datetime


class Token(BaseModel):
    access_token: str
    token_type: str


class PasswordUpdate(BaseModel):
    current_password: str
    new_password: str = Field(..., min_length=6, description="Must be at least 6 characters")


# ==========================================
# MONITOR & INCIDENT SCHEMAS
# ==========================================

class MonitorBase(BaseModel):
    """Shared fields used when creating or returning a monitor."""
    name: str
    url: HttpUrl
    expected_status: int = Field(default=200, ge=100, le=599)
    check_interval_mins: int = Field(default=2, ge=1, le=15, description="Polling interval in minutes (1–15)")


class MonitorCreate(MonitorBase):
    pass


class MonitorUpdate(BaseModel):
    """All fields optional so PATCH requests only update what the client sends."""
    name: str | None = None
    url: HttpUrl | None = None
    expected_status: int | None = Field(default=None, ge=100, le=599)
    check_interval_mins: int | None = Field(default=None, ge=1, le=15)


class MonitorResponse(MonitorBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    current_status: str
    ssl_expires_at: datetime | None
    next_check_at: datetime
    created_at: datetime


class IncidentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    started_at: datetime
    resolved_at: datetime | None
    cause: str


# ==========================================
# DASHBOARD & ANALYTICS SCHEMAS
# ==========================================

class Chart7dItem(BaseModel):
    day: str      # e.g. "Mon", "Tue"
    avg_ms: float


class MonitorSummaryResponse(BaseModel):
    last_hour_average_ms: float
    last_downtime_at: str
    seven_day_uptime_percentage: float
    chart_7d: list[Chart7dItem]


class Chart24hItem(BaseModel):
    time: str     # e.g. "14:30"
    ping: int     # Response time in ms (0 if check failed)


class LatestCheckResponse(BaseModel):
    time: str
    ping: int