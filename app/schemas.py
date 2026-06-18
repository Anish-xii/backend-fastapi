from pydantic import BaseModel, EmailStr, HttpUrl, Field
from datetime import datetime
from typing import List

# -- AUTH SCHEMAS --
class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=6, description="Password must be at least 6 characters")

class UserResponse(BaseModel):
    id: int
    email: EmailStr
    created_at: datetime
    class Config:
        from_attributes = True

class Token(BaseModel):
    access_token: str
    token_type: str

class PasswordUpdate(BaseModel):
    current_password: str
    new_password: str = Field(..., min_length=6, description="Password must be at least 6 characters")


# -- MONITOR SCHEMA ---
class MonitorCreate(BaseModel):
    name: str
    url: HttpUrl
    expected_status: int = Field(default=200, ge=100, le=599)
    check_interval_mins: int = Field(default=2, ge=1, le=15, description="Interval in minutes (1-15)")

class MonitorResponse(BaseModel):
    id: int
    name: str
    url: HttpUrl
    expected_status: int
    check_interval_mins: int
    current_status: str
    ssl_expires_at: datetime | None
    next_check_at: datetime
    created_at: datetime
    class Config:
        from_attributes = True

class IncidentResponse(BaseModel):
    id: int
    started_at: datetime
    resolved_at: datetime | None
    cause: str
    class Config:
        from_attributes = True

class MonitorUpdate(BaseModel):
    name: str | None = None
    url: HttpUrl | None = None
    expected_status: int | None = Field(default=200, ge=100, le=599)
    check_interval_mins: int | None = Field(default=2, ge=1, le=15)


# --- ANALYTICS RESPONSE SCHEMAS ---
class Chart7dItem(BaseModel):
    day: str
    avg_ms: float

class MonitorSummaryResponse(BaseModel):
    last_hour_average_ms: float
    last_downtime_at: str
    seven_day_uptime_percentage: float
    chart_7d: List[Chart7dItem]

class Chart24hItem(BaseModel):
    time: str
    ping: int

class LatestCheckResponse(BaseModel):
    time: str
    ping: int