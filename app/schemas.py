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