from pydantic import BaseModel, EmailStr, HttpUrl
from datetime import datetime
from typing import List

class UserCreate(BaseModel):
    email: EmailStr
    password: str

class UserResponse(BaseModel):
    id: int
    email: EmailStr
    created_at: datetime

    class Config:
        from_attributes = True

class Token(BaseModel):
    access_token: str
    token_type: str

class MonitorCreate(BaseModel):
    name: str
    url: HttpUrl
    expected_status: int = 200

class MonitorResponse(BaseModel):
    id: int
    name: str
    url: HttpUrl
    expected_status: int
    created_at: datetime

    class Config:
        from_attributes = True

class CheckResponse(BaseModel):
    id: int
    is_up: bool
    status_code: int | None
    response_time_ms: int | None
    checked_at: datetime

    class Config:
        from_attributes = True

class MonitorStats(BaseModel):
    total_checks: int
    uptime_percentage: float
    average_response_time_ms: float