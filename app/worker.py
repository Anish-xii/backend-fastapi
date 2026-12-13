import asyncio
import socket
import ssl
import time
from collections import defaultdict
from datetime import datetime, timedelta, UTC
from urllib.parse import urlparse

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import AsyncSessionLocal
from app.models import Monitor, Check, DailyStat, Incident


def get_ssl_expiry(url: str) -> datetime | None:
    """
    Connect directly to port 443 via a raw TLS socket to read the SSL certificate's
    expiration date. Synchronous by nature, so callers run it in a worker thread.
    """
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname:
        return None

    try:
        context = ssl.create_default_context()
        with socket.create_connection((parsed.hostname, 443), timeout=5) as sock:
            with context.wrap_socket(sock, server_hostname=parsed.hostname) as ssock:
                cert = ssock.getpeercert()
                expiry = datetime.strptime(cert["notAfter"], "%b %d %H:%M:%S %Y %Z")
                return expiry.replace(tzinfo=UTC)
    except Exception:
        return None


async def ping_url(client: httpx.AsyncClient, monitor: Monitor, db: AsyncSession) -> None:
    """Execute one full health check cycle for a single monitor."""
    start_time = time.perf_counter()
    is_up = False
    status_code: int | None = None
    error_msg: str | None = None

    # 1. Check SSL certificate expiry in a thread so socket I/O doesn't block the event loop
    ssl_expiry = await asyncio.to_thread(get_ssl_expiry, monitor.url)
    if ssl_expiry:
        monitor.ssl_expires_at = ssl_expiry

    # 2. Send HTTP GET request and compare response status against expected_status
    try:
        response = await client.get(monitor.url, timeout=10.0, follow_redirects=True)
        status_code = response.status_code
        if status_code == monitor.expected_status:
            is_up = True
        else:
            error_msg = f"Unexpected Status: {status_code}"
    except httpx.ConnectTimeout:
        error_msg = "Connection Timeout"
    except httpx.RequestError as exc:
        error_msg = str(exc)[:255]

    response_time_ms = int((time.perf_counter() - start_time) * 1000)

    # 3. Record raw check result
    db.add(
        Check(
            monitor_id=monitor.id,
            is_up=is_up,
            status_code=status_code,
            response_time_ms=response_time_ms if is_up else None,
            error_message=error_msg,
        )
    )

    # 4. Handle UP <-> DOWN state transitions and incident lifecycle
    if not is_up and monitor.current_status == "UP":
        monitor.current_status = "DOWN"
        db.add(Incident(monitor_id=monitor.id, cause=error_msg or "Unknown Error"))

    elif is_up and monitor.current_status == "DOWN":
        monitor.current_status = "UP"
        active_incident = await db.scalar(
            select(Incident)
            .where(Incident.monitor_id == monitor.id, Incident.resolved_at.is_(None))
            .order_by(Incident.started_at.desc())
        )
        if active_incident:
            active_incident.resolved_at = datetime.now(UTC)

    # 5. Schedule next check based on monitor's configured interval
    monitor.next_check_at = datetime.now(UTC) + timedelta(minutes=monitor.check_interval_mins)


async def check_due_monitors() -> None:
    """Fetch all monitors whose next_check_at timestamp has passed and ping them concurrently."""
    async with AsyncSessionLocal() as db:
        now = datetime.now(UTC)
        result = await db.execute(select(Monitor).where(Monitor.next_check_at <= now))
        due_monitors = result.scalars().all()

        if not due_monitors:
            return

        headers = {"User-Agent": "PulseCheckMonitor/1.0 (+https://pulse-chk.vercel.app)"}
        async with httpx.AsyncClient(headers=headers) as client:
            await asyncio.gather(*(ping_url(client, monitor, db) for monitor in due_monitors))

        await db.commit()

async def start_scheduler() -> None:
    """Background loop that checks for due monitors every 60 seconds."""
    while True:
        try:
            await check_due_monitors()
        except Exception as exc:
            print(f"❌ Polling worker error (continuing loop): {exc}")
        await asyncio.sleep(60)


async def rollup_and_purge_old_data() -> None:
    """
    Aggregates raw Check records older than 7 days into DailyStat summaries,
    then deletes the raw rows to keep database storage bounded.
    """
    cutoff = datetime.now(UTC) - timedelta(days=7)

    async with AsyncSessionLocal() as db:
        result = await db.execute(select(Check).where(Check.checked_at < cutoff))
        old_checks = result.scalars().all()

        if not old_checks:
            return

        # Group expired checks by (monitor_id, calendar_date)
        grouped: dict[tuple[int, object], list[Check]] = defaultdict(list)
        for check in old_checks:
            grouped[(check.monitor_id, check.checked_at.date())].append(check)

        for (monitor_id, check_date), checks in grouped.items():
            up_checks = [c for c in checks if c.is_up]
            latencies = [c.response_time_ms for c in up_checks if c.response_time_ms is not None]

            uptime_pct = (len(up_checks) / len(checks)) * 100
            avg_latency = (sum(latencies) / len(latencies)) if latencies else 0.0

            db.add(
                DailyStat(
                    monitor_id=monitor_id,
                    date=check_date,
                    uptime_percentage=round(uptime_pct, 2),
                    average_response_time_ms=round(avg_latency, 2),
                )
            )

        for check in old_checks:
            await db.delete(check)

        await db.commit()
        print(f"🧹 Data retention complete: rolled up and purged {len(old_checks)} old checks.")


async def start_retention_scheduler() -> None:
    """Background loop that runs data rollup and cleanup once every 24 hours."""
    while True:
        try:
            await rollup_and_purge_old_data()
        except Exception as exc:
            print(f"❌ Retention worker error (continuing loop): {exc}")
        await asyncio.sleep(86400)