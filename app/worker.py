import asyncio
import httpx
import time
import ssl
import socket
from urllib.parse import urlparse
from sqlalchemy.future import select
from sqlalchemy import func
from app.database import AsyncSessionLocal
from app.models import Monitor, Check, DailyStat, Incident
from datetime import datetime, timedelta, UTC

def get_ssl_expiry(url: str) -> datetime | None:
    """Synchronous function to grab SSL certificate expiration date."""
    parsed = urlparse(url)
    if parsed.scheme != "https":
        return None
    hostname = parsed.hostname
    try:
        context = ssl.create_default_context()
        with socket.create_connection((hostname, 443), timeout=5) as sock:
            with context.wrap_socket(sock, server_hostname=hostname) as ssock:
                cert = ssock.getpeercert()
                expiry = datetime.strptime(cert['notAfter'], "%b %d %H:%M:%S %Y %Z")
                return expiry.replace(tzinfo=UTC)
    except Exception:
        return None

async def ping_url(client: httpx.AsyncClient, monitor: Monitor, db_session):
    start_time = time.perf_counter()
    is_up = False
    status_code = None
    error_msg = None

    # 1. Grab SSL Data
    ssl_expiry = await asyncio.to_thread(get_ssl_expiry, monitor.url)
    if ssl_expiry:
        monitor.ssl_expires_at = ssl_expiry

    # 2. Ping the URL
    try:
        response = await client.get(monitor.url, timeout=10.0, follow_redirects=True)
        status_code = response.status_code
        if status_code == monitor.expected_status:
            is_up = True
        else:
            error_msg = f"Unexpected Status: {status_code}"
    except httpx.ConnectTimeout:
        error_msg = "Connection Timeout"
    except httpx.RequestError as e:
        error_msg = str(e)[:255]

    response_time_ms = int((time.perf_counter() - start_time) * 1000)

    new_check = Check(
        monitor_id=monitor.id,
        is_up=is_up,
        status_code=status_code,
        response_time_ms=response_time_ms if is_up else None,
        error_message=error_msg
    )
    db_session.add(new_check)

    # 4. STATE TRANSITION
    if not is_up and monitor.current_status == "UP":
        monitor.current_status = "DOWN"
        new_incident = Incident(monitor_id=monitor.id, cause=error_msg or "Unknown Error")
        db_session.add(new_incident)

    elif is_up and monitor.current_status == "DOWN":
        # when its up again
        monitor.current_status = "UP"
        active_incident_result = await db_session.execute(
            select(Incident)
            .where(Incident.monitor_id == monitor.id, Incident.resolved_at == None)
            .order_by(Incident.started_at.desc())
        )
        active_incident = active_incident_result.scalars().first()
        if active_incident:
            active_incident.resolved_at = datetime.now(UTC)

    # schedule next check
    monitor.next_check_at = datetime.now(UTC) + timedelta(minutes=monitor.check_interval_mins)


async def check_all_monitors():
    """Fetches all monitors from DB and runs checks concurrently."""
    async with AsyncSessionLocal() as db:
        now = datetime.now(UTC)
        result = await db.execute(select(Monitor).where(Monitor.next_check_at <= now))
        monitors = result.scalars().all()

        if not monitors:
            return

        async with httpx.AsyncClient() as client:
            tasks = [ping_url(client, monitor, db) for monitor in monitors]
            await asyncio.gather(*tasks)

        await db.commit()

async def start_scheduler():
    """The infinite loop that triggers the checks every 60 seconds."""
    while True:
        try:
            await check_all_monitors()
        except Exception as e:
            print(f"❌ Worker crashed, but keeping loop alive: {e}")
        await asyncio.sleep(60)

async def rollup_and_purge_old_data():
    """Runs once a day to convert 7-day-old checks into a single daily stat, then deletes the raw checks."""
    cutoff_date = datetime.now(UTC) - timedelta(days=7)
    target_date = cutoff_date.date()

    async with AsyncSessionLocal() as db:
        monitors_result = await db.execute(select(Monitor))
        monitors = monitors_result.scalars().all()

        for monitor in monitors:
            checks_result = await db.execute(
                select(Check).where(
                    Check.monitor_id == monitor.id,
                    func.date(Check.checked_at) == target_date
                )
            )
            old_checks = checks_result.scalars().all()

            if not old_checks:
                continue

            total_checks = len(old_checks)
            up_checks = sum(1 for c in old_checks if c.is_up)
            valid_latencies = [c.response_time_ms for c in old_checks if c.is_up and c.response_time_ms is not None]

            uptime_pct = (up_checks / total_checks) * 100
            avg_latency = sum(valid_latencies) / len(valid_latencies) if valid_latencies else 0.0

            daily_stat = DailyStat(
                monitor_id=monitor.id,
                date=target_date,
                uptime_percentage=round(uptime_pct, 2),
                average_response_time_ms=round(avg_latency, 2)
            )
            db.add(daily_stat)

            for check in old_checks:
                await db.delete(check)

        await db.commit()
        print(f"🧹 Data retention complete. Purged logs from {target_date}.")

async def start_retention_scheduler():
    """An infinite loop that triggers the cleanup job once every 24 hours."""
    while True:
        try:
            await rollup_and_purge_old_data()
        except Exception as e:
            print(f"❌ Retention Worker crashed: {e}")
        await asyncio.sleep(86400)