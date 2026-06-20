from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy import func

from app.database import engine, Base, get_db
from app.models import User, Monitor, Check, Incident
from app.schemas import (
    UserCreate, UserResponse, Token, MonitorCreate, MonitorResponse,
    MonitorUpdate, PasswordUpdate, MonitorSummaryResponse, Chart24hItem, LatestCheckResponse, IncidentResponse
)
from app.auth import hash_password, verify_password, create_access_token, get_current_user
from typing import List
from contextlib import asynccontextmanager
import asyncio
from app.worker import start_scheduler, start_retention_scheduler
from datetime import datetime, timedelta, UTC


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    ping_task = asyncio.create_task(start_scheduler())
    cleanup_task = asyncio.create_task(start_retention_scheduler())

    yield

    ping_task.cancel()
    cleanup_task.cancel()


app = FastAPI(title="PulseCheck API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "https://pulse-chk.vercel.app"
    ],
    allow_credentials=True,
    allow_methods=["*"],  # Allows all methods (GET, POST, PATCH, DELETE)
    allow_headers=["*"],  # Allows all headers (especially our Authorization token)
)


# --- AUTH ROUTES ---
@app.post("/auth/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register(user_in: UserCreate, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(User).where(User.email == user_in.email))
    if result.scalars().first():
        raise HTTPException(status_code=400, detail="Email already registered")

    new_user = User(email=user_in.email, password_hash=hash_password(user_in.password))
    db.add(new_user)
    await db.commit()
    await db.refresh(new_user)
    return new_user


@app.post("/auth/login", response_model=Token)
async def login(form_data: OAuth2PasswordRequestForm = Depends(), db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(User).where(User.email == form_data.username))
    user = result.scalars().first()

    if not user or not verify_password(form_data.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Incorrect email or password")

    access_token = create_access_token(data={"sub": user.email})
    return {"access_token": access_token, "token_type": "bearer"}


@app.get("/auth/me", response_model=UserResponse)
async def get_me(current_user: User = Depends(get_current_user)):
    return current_user


@app.patch("/auth/password", status_code=status.HTTP_200_OK)
async def update_password(password_in: PasswordUpdate, db: AsyncSession = Depends(get_db),
                          current_user: User = Depends(get_current_user)):
    if not verify_password(password_in.current_password, current_user.password_hash):
        raise HTTPException(status_code=400, detail="Incorrect current password")

    current_user.password_hash = hash_password(password_in.new_password)
    await db.commit()
    return {"message": "Password updated successfully"}


# --- MONITOR ROUTES ---
@app.post("/monitors", response_model=MonitorResponse, status_code=status.HTTP_201_CREATED)
async def create_monitor(monitor_in: MonitorCreate, db: AsyncSession = Depends(get_db),
                         current_user: User = Depends(get_current_user)):
    new_monitor = Monitor(
        user_id=current_user.id,
        name=monitor_in.name,
        url=str(monitor_in.url),
        expected_status=monitor_in.expected_status,
        check_interval_mins=monitor_in.check_interval_mins,
    )
    db.add(new_monitor)
    await db.commit()
    await db.refresh(new_monitor)
    return new_monitor


@app.get("/monitors", response_model=List[MonitorResponse])
async def get_monitors(db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user)):
    result = await db.execute(select(Monitor).where(Monitor.user_id == current_user.id))
    return result.scalars().all()


@app.patch("/monitors/{monitor_id}", response_model=MonitorResponse)
async def update_monitor(monitor_id: int, monitor_in: MonitorUpdate, db: AsyncSession = Depends(get_db),
                         current_user: User = Depends(get_current_user)):
    result = await db.execute(select(Monitor).where(Monitor.id == monitor_id, Monitor.user_id == current_user.id))
    monitor = result.scalars().first()

    if not monitor:
        raise HTTPException(status_code=404, detail="Monitor not found")

    if monitor_in.name is not None:
        monitor.name = monitor_in.name
    if monitor_in.url is not None:
        monitor.url = str(monitor_in.url)
    if monitor_in.expected_status is not None:
        monitor.expected_status = monitor_in.expected_status
    if monitor_in.check_interval_mins is not None:
        monitor.check_interval_mins = monitor_in.check_interval_mins

    await db.commit()
    await db.refresh(monitor)
    return monitor


@app.delete("/monitors/{monitor_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_monitor(monitor_id: int, db: AsyncSession = Depends(get_db),
                         current_user: User = Depends(get_current_user)):
    result = await db.execute(select(Monitor).where(Monitor.id == monitor_id, Monitor.user_id == current_user.id))
    monitor = result.scalars().first()

    if not monitor:
        raise HTTPException(status_code=404, detail="Monitor not found")

    await db.delete(monitor)
    await db.commit()
    return None

@app.get("/monitors/{monitor_id}/incidents", response_model=List[IncidentResponse])
async def get_monitor_incidents(
    monitor_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    # check user
    monitor = await db.scalar(select(Monitor).where(Monitor.id == monitor_id, Monitor.user_id == current_user.id))
    if not monitor:
        raise HTTPException(status_code=404, detail="Monitor not found")

    # all incidents for this monitor (newest first)
    result = await db.execute(
        select(Incident)
        .where(Incident.monitor_id == monitor_id)
        .order_by(Incident.started_at.desc())
    )
    return result.scalars().all()

# --- ANALYTICS ROUTES ---
@app.get("/monitors/{monitor_id}/summary", response_model=MonitorSummaryResponse)
async def get_monitor_summary(monitor_id: int, db: AsyncSession = Depends(get_db),
                              current_user: User = Depends(get_current_user)):
    monitor = await db.scalar(select(Monitor).where(Monitor.id == monitor_id, Monitor.user_id == current_user.id))
    if not monitor:
        raise HTTPException(status_code=404, detail="Monitor not found")

    now = datetime.now(UTC)
    one_hour_ago = now - timedelta(hours=1)
    seven_days_ago = now - timedelta(days=7)

    last_hour_avg = await db.scalar(
        select(func.avg(Check.response_time_ms))
        .where(Check.monitor_id == monitor_id, Check.checked_at >= one_hour_ago, Check.is_up == True)
    )

    last_dt = await db.scalar(
        select(Check.checked_at)
        .where(Check.monitor_id == monitor_id, Check.is_up == False)
        .order_by(Check.checked_at.desc())
        .limit(1)
    )

    total_7d = await db.scalar(
        select(func.count(Check.id)).where(Check.monitor_id == monitor_id, Check.checked_at >= seven_days_ago)) or 0
    up_7d = await db.scalar(
        select(func.count(Check.id)).where(Check.monitor_id == monitor_id, Check.checked_at >= seven_days_ago,
                                           Check.is_up == True)) or 0
    uptime_pct = (up_7d / total_7d * 100) if total_7d > 0 else 100.0

    raw_7d = await db.execute(
        select(func.date(Check.checked_at).label("day"), func.avg(Check.response_time_ms).label("avg"))
        .where(Check.monitor_id == monitor_id, Check.checked_at >= seven_days_ago, Check.is_up == True)
        .group_by(func.date(Check.checked_at))
        .order_by(func.date(Check.checked_at).asc())
    )

    return {
        "last_hour_average_ms": round(last_hour_avg or 0.0, 2),
        "last_downtime_at": last_dt.isoformat() if last_dt else "Never",
        "seven_day_uptime_percentage": round(uptime_pct, 2),
        "chart_7d": [{"day": row.day.strftime("%a"), "avg_ms": round(row.avg or 0.0, 2)} for row in raw_7d.all()]
    }


@app.get("/monitors/{monitor_id}/chart/24h", response_model=List[Chart24hItem])
async def get_24h_chart(monitor_id: int, db: AsyncSession = Depends(get_db),
                        current_user: User = Depends(get_current_user)):
    monitor = await db.scalar(select(Monitor).where(Monitor.id == monitor_id, Monitor.user_id == current_user.id))
    if not monitor:
        raise HTTPException(status_code=404, detail="Monitor not found")

    twenty_four_hours_ago = datetime.now(UTC) - timedelta(hours=24)
    result = await db.execute(
        select(Check.checked_at, Check.response_time_ms, Check.is_up)
        .where(Check.monitor_id == monitor_id, Check.checked_at >= twenty_four_hours_ago)
        .order_by(Check.checked_at.asc())
    )

    return [{"time": row.checked_at.strftime("%H:%M"), "ping": row.response_time_ms if row.is_up else 0} for row in
            result.all()]


@app.get("/monitors/{monitor_id}/checks/latest", response_model=LatestCheckResponse)
async def get_latest_check(monitor_id: int, db: AsyncSession = Depends(get_db),
                           current_user: User = Depends(get_current_user)):
    monitor = await db.scalar(select(Monitor).where(Monitor.id == monitor_id, Monitor.user_id == current_user.id))
    if not monitor:
        raise HTTPException(status_code=404, detail="Monitor not found")

    latest = await db.scalar(
        select(Check)
        .where(Check.monitor_id == monitor_id)
        .order_by(Check.checked_at.desc())
        .limit(1)
    )

    if not latest:
        raise HTTPException(status_code=404, detail="No checks recorded yet")

    return {"time": latest.checked_at.strftime("%H:%M"), "ping": latest.response_time_ms if latest.is_up else 0}