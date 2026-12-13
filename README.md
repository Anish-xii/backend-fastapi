```markdown
# PulseCheck — Website Uptime & SSL Monitoring API

PulseCheck is a lightweight backend service that watches your websites and APIs around the clock. You give it a URL and a check interval (1–15 minutes), and it continuously pings the endpoint in the background—tracking response times, checking SSL certificate expiration dates, and logging incidents whenever a site goes down.

### Who is this for?
* **Solo developers & indie hackers:** Catch outages before users do, and keep free-tier cloud servers (like Render or Railway) warm so they don't spin down from inactivity.
* **Freelancers & small teams:** Monitor multiple client sites, response latency, and SSL renewal deadlines from one place.

---

## Live Links & Demo Access

* **Live Dashboard:** [https://pulse-chk.vercel.app](https://pulse-chk.vercel.app)
* **Interactive API Docs (Swagger):** [https://pulsecheck-api-nmv6.onrender.com/docs](https://pulsecheck-api-nmv6.onrender.com/docs)

> **Quick Demo Login** *(use these credentials on the live dashboard to explore pre-configured monitors without signing up)*:
> * **Email:** `demo@pulsecheck.dev`
> * **Password:** `DemoPass123!`

---

## What It Does

* **Concurrent Background Polling:** Uses `asyncio` and `httpx` to ping all due URLs simultaneously every 60 seconds without blocking incoming API requests.
* **SSL Certificate Expiry Checks:** Connects directly via Python's `ssl` and `socket` libraries (offloaded to a worker thread) to read TLS certificate expiration dates.
* **Automatic Incident Tracking:** Detects `UP` $\rightarrow$ `DOWN` transitions, records the exact failure reason (e.g., `502`, `Connection Timeout`), and automatically resolves the incident when the site recovers.
* **Data Retention & Rollups:** Aggregates raw check logs older than 7 days into daily uptime/latency summaries (`DailyStat`) and purges old raw rows every 24 hours to keep database storage small.
* **JWT Authentication:** Secures user accounts and monitor data with `bcrypt` password hashing and OAuth2 Bearer tokens.

---

## Tech Stack

* **Framework:** FastAPI (Python 3.13)
* **Database & ORM:** PostgreSQL with Async SQLAlchemy (`asyncpg`)
* **Networking & Workers:** `httpx`, `asyncio`, standard library `ssl` & `socket`
* **Validation & Auth:** Pydantic v2, `PyJWT`, `bcrypt`

---

## Project Structure

```text
backend-fastapi/
├── app/
│   ├── __init__.py
│   ├── main.py        # FastAPI app, lifespan startup, and REST API routes
│   ├── worker.py      # Background loops for URL polling, SSL checks, and 7-day data cleanup
│   ├── models.py      # SQLAlchemy ORM tables (User, Monitor, Check, Incident, DailyStat)
│   ├── schemas.py     # Pydantic request/response validation models
│   ├── auth.py        # Password hashing and JWT token creation/verification
│   ├── database.py    # Async database engine and session dependency
│   └── config.py      # Environment variable configuration
├── requirements.txt
└── README.md

```

---

## API Overview

| Method | Endpoint | Description |
| --- | --- | --- |
| `POST` | `/auth/register` | Create a new user account |
| `POST` | `/auth/login` | Log in and receive a JWT access token |
| `GET` | `/auth/me` | Get the currently logged-in user |
| `PATCH` | `/auth/password` | Update account password |
| `POST` | `/monitors` | Add a new URL to monitor |
| `GET` | `/monitors` | List all monitors belonging to the user |
| `PATCH` | `/monitors/{id}` | Update monitor name, URL, expected status, or interval |
| `DELETE` | `/monitors/{id}` | Delete a monitor and its history |
| `GET` | `/monitors/{id}/summary` | Get 1h average latency, 7-day uptime %, and daily chart data |
| `GET` | `/monitors/{id}/chart/24h` | Get 24-hour response time series |
| `GET` | `/monitors/{id}/checks/latest` | Get the most recent ping result |
| `GET` | `/monitors/{id}/incidents` | View downtime incident history and root causes |

---

## Running Locally

**1. Clone the repository**

```bash
git clone [https://github.com/Anish-xii/backend-fastapi.git](https://github.com/Anish-xii/backend-fastapi.git)
cd backend-fastapi

```

**2. Create and activate a virtual environment**

```bash
python -m venv .venv
source .venv/bin/activate        # macOS / Linux
# .venv\Scripts\activate         # Windows

```

**3. Install dependencies**

```bash
pip install -r requirements.txt

```

**4. Create a `.env` file in the project root**

```env
DATABASE_URL=postgresql+asyncpg://user:password@localhost:5432/pulsecheck
JWT_SECRET=change-this-to-a-long-random-secret
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=60

```

**5. Start the server**

```bash
uvicorn app.main:app --reload

```

Once running, open `http://localhost:8000/docs` to test endpoints interactively.

```

---

### Two Quick Heads-Up Before You Push
1. **Register the demo account:** Once you push and deploy, hit `POST /auth/register` on your live `/docs` page with `demo@pulsecheck.dev` / `DemoPass123!` and add 1–2 monitors (like `[https://komodohub.vercel.app/](https://komodohub.vercel.app/)...`) so anyone testing those credentials sees live charts immediately.
2. **Watch out when deploying FastAPI background workers on Vercel:** Vercel runs Python apps as **serverless functions**—meaning the container freezes/shuts down seconds after answering an HTTP request, which stops infinite `while True:` loops (`start_scheduler()`) from running continuously.
   * If you want the **background worker to keep pinging 24/7** without sleeping, keep the backend on a persistent container host (like **Render**, **Railway**, or **Fly.io**—and monitor your own Render URL with PulseCheck to prevent cold starts!), OR trigger a `/cron/ping` endpoint via **Vercel Cron Jobs** / **GitHub Actions** every few minutes if you move to Vercel.

```