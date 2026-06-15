from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.database import engine, Base, get_db
from app.models import User, Monitor
from app.schemas import UserCreate, UserResponse, Token, MonitorCreate, MonitorResponse
from app.auth import hash_password, verify_password, create_access_token, get_current_user
from typing import List
from contextlib import asynccontextmanager
import asyncio
from app.worker import start_scheduler


@asynccontextmanager
async def lifespan(app: FastAPI):
    # --- Execute before server starts taking requests ---
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    # Launch the background worker in a separate asynchronous task
    worker_task = asyncio.create_task(start_scheduler())

    yield

    # --- Execute when server is shutting down ---
    worker_task.cancel()


app = FastAPI(title="PulseCheck API Core", lifespan=lifespan)



@app.post("/auth/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register(user_in: UserCreate, db: AsyncSession = Depends(get_db)):
    # Check if user exists
    result = await db.execute(select(User).where(User.email == user_in.email))
    if result.scalars().first():
        raise HTTPException(status_code=400, detail="Email already registered")

    # Store clean hash
    new_user = User(
        email=user_in.email,
        password_hash=hash_password(user_in.password)
    )
    db.add(new_user)
    await db.commit()
    await db.refresh(new_user)
    return new_user


@app.post("/auth/login", response_model=Token)
async def login(form_data: OAuth2PasswordRequestForm = Depends(), db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(User).where(User.email == form_data.username))
    user = result.scalars().first()

    if not user or not verify_password(form_data.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    access_token = create_access_token(data={"sub": user.email})
    return {"access_token": access_token, "token_type": "bearer"}


@app.get("/auth/me", response_model=UserResponse)
async def get_me(current_user: User = Depends(get_current_user)):
    return current_user


# --- MONITOR ROUTES ---

@app.post("/monitors", response_model=MonitorResponse, status_code=status.HTTP_201_CREATED)
async def create_monitor(
        monitor_in: MonitorCreate,
        db: AsyncSession = Depends(get_db),
        current_user: User = Depends(get_current_user)
):
    new_monitor = Monitor(
        user_id=current_user.id,
        name=monitor_in.name,
        url=str(monitor_in.url),  # Pydantic HttpUrl object back to string
        expected_status=monitor_in.expected_status
    )
    db.add(new_monitor)
    await db.commit()
    await db.refresh(new_monitor)
    return new_monitor


@app.get("/monitors", response_model=List[MonitorResponse])
async def get_monitors(
        db: AsyncSession = Depends(get_db),
        current_user: User = Depends(get_current_user)
):
    # fetch monitors the currently logged-in user
    result = await db.execute(select(Monitor).where(Monitor.user_id == current_user.id))
    return result.scalars().all()


@app.delete("/monitors/{monitor_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_monitor(
        monitor_id: int,
        db: AsyncSession = Depends(get_db),
        current_user: User = Depends(get_current_user)
):
    # check owner before deletion
    result = await db.execute(
        select(Monitor).where(Monitor.id == monitor_id, Monitor.user_id == current_user.id)
    )
    monitor = result.scalars().first()

    if not monitor:
        raise HTTPException(status_code=404, detail="Monitor not found")

    await db.delete(monitor)
    await db.commit()
    return None