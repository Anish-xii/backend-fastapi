import asyncio
import httpx
import time
from sqlalchemy.future import select
from app.database import AsyncSessionLocal
from app.models import Monitor, Check


async def ping_url(client: httpx.AsyncClient, monitor: Monitor, db_session):
    """Hits a single URL, measures the response time, and saves it."""
    start_time = time.perf_counter()

    is_up = False
    status_code = None

    try:
        # Timeout after 10 seconds
        response = await client.get(monitor.url, timeout=10.0, follow_redirects=True)
        status_code = response.status_code
        # is it up
        if status_code == monitor.expected_status:
            is_up = True

    except httpx.RequestError:
        # This catches DNS failures, refused connections, etc.
        pass

    # Calculate how long it took in milliseconds
    response_time_ms = int((time.perf_counter() - start_time) * 1000)

    # Save the result to the database
    new_check = Check(
        monitor_id=monitor.id,
        is_up=is_up,
        status_code=status_code,
        response_time_ms=response_time_ms
    )
    db_session.add(new_check)


async def check_all_monitors():
    """Fetches all monitors from DB and runs checks concurrently."""
    async with AsyncSessionLocal() as db:
        result = await db.execute(select(Monitor))
        monitors = result.scalars().all()

        if not monitors:
            return

        # Use a single connection pool for all concurrent requests
        async with httpx.AsyncClient() as client:
            # Create a list of tasks to run at the exact same time
            tasks = [ping_url(client, monitor, db) for monitor in monitors]
            await asyncio.gather(*tasks)

        await db.commit()  # Save all checks at once


async def start_scheduler():
    """The infinite loop that triggers the checks every 60 seconds."""
    while True:
        print("🕒 Running background health checks...")
        try:
            await check_all_monitors()
        except Exception as e:
            print(f"❌ Worker crashed, but keeping loop alive: {e}")

        # Wait 60 seconds before checking again
        await asyncio.sleep(60)