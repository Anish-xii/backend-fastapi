# PulseCheck API (Backend)

PulseCheck is a production-grade infrastructure monitoring backend built with Python and FastAPI. It utilises asynchronous background workers to continuously poll target URLs, tracking system uptime, network latency, and SSL certificate health. When an endpoint fails, the system automatically handles state transitions and generates detailed incident ledgers for diagnostic review.

## Core Features
* **Asynchronous Polling:** Non-blocking background workers ping endpoints at user-defined intervals using `httpx`.
* **SSL Security Tracking:** Automatically extracts and evaluates SSL/TLS certificate expiration dates via Python sockets.
* **Incident Ledger:** Tracks state changes (UP to DOWN) and logs the exact root cause (e.g., `502 Bad Gateway`, `Connection Timeout`) and downtime duration.
* **Standardized Authentication:** Secures user data using strict OAuth2 protocols and JWT (JSON Web Tokens).
* **Automatic Documentation:** Generates interactive OpenAPI (Swagger) documentation automatically.

## Project Links
* **Interactive API Docs (Swagger):**  [API-Docs](https://pulsecheck-api-nmv6.onrender.com/docs)
* **Live Frontend App:** [Pulse-Chk](https://pulse-chk.vercel.app)

## Tech Stack
* **Framework:** [FastAPI](https://fastapi.tiangolo.com/) (Python)
* **Database & ORM:** PostgreSQL, [SQLAlchemy](https://www.sqlalchemy.org/)
* **Async Networking:** `httpx`, `asyncio`, native `ssl` & `socket` libraries
* **Security:** `passlib` (Bcrypt hashing), `python-jose` (JWT)

## Database Schema
<img width="2270" height="1608" alt="supabase-schema-iygathrgkkvltnppgssn" src="https://github.com/user-attachments/assets/e9e82a91-fe7c-43db-afd6-dad45b24571a" />

## How to Run Locally

**1. Clone the repository**
```bash
git clone https://github.com/Anish-xii/backend-fastapi.git
cd backend-fastapi
````

**2. Set up a virtual environment**

```bash
python -m venv .venv
source .venv/bin/activate  # On Windows use: .venv\Scripts\activate
```

**3. Install dependencies**

```bash
pip install -r requirements.txt
```

**4. Configure Environment Variables**
Create a `.env` file in the root directory and add your database and security keys:

```env
DATABASE_URL=postgresql://user:password@db.supabase.co:5432/postgres
SECRET_KEY=your_super_secret_jwt_key
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=1440
```

**5. Start the development server**

```bash
uvicorn app.main:app --reload
```

*The API will be available at `http://localhost:8000` and the interactive docs will be at `http://localhost:8000/docs`.*
