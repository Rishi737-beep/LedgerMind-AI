# LedgerMind AI

A complete, **locally-running** AI-powered financial intelligence application:

- Revenue / expense / net-profit dashboard with cash-flow, expense breakdown and revenue-trend charts
- **Invoice Intelligence** — upload PDF/image invoices → OCR (PaddleOCR for scans, embedded-text for digital PDFs) → Gemini or rule-based extraction of vendor, GSTIN, invoice number, dates, tax and total → duplicate detection → manual correction → approval posts a ledger transaction
- **Expense Management** — manual CRUD, automatic categorisation (rules + a Scikit-learn model trained on your confirmations), monthly analysis, unusual-expense detection
- **Bank Statement Analysis** — CSV/Excel import with column auto-mapping and duplicate skipping, reconciliation matching against invoices/ledger entries, outstanding-invoice tracking
- **AI Finance Assistant** — answers questions from your real database records (expenses this month, revenue comparison, top suppliers, why expenses rose, outstanding invoices…). Orchestrated with LangGraph when installed; Gemini only rephrases, numbers always come from PostgreSQL calculations
- **Financial Reports** — monthly revenue/expense/net reports with CSV, Excel and PDF exports
- Landing page, login/registration (JWT), settings with live system diagnostics

**No Docker, no cloud, no Kubernetes.** Python + FastAPI + PostgreSQL backend, React + Tailwind frontend, everything on your machine.

---

## Tech stack

| Layer | Technology |
|---|---|
| Frontend | React 18 (JavaScript), Vite, Tailwind CSS 3, Recharts, Lucide React, React Router, Axios |
| Backend | Python, FastAPI, SQLAlchemy 2, Pydantic v2, PyJWT |
| Database | PostgreSQL (SQLite fallback only if `DATABASE_URL` is unset — same schema) |
| AI/ML | Gemini API (optional), PaddleOCR, LangChain + LangGraph, Scikit-learn, Pandas/NumPy |
| Reports | Pandas/openpyxl (Excel), ReportLab (PDF) |

## Prerequisites

- **Python 3.11** (strongly recommended — PaddlePaddle CPU wheels are most reliable there; the app also runs on newer Pythons, but OCR install may fail on some)
- **Node.js 20 LTS** + npm
- **PostgreSQL 16 or 17** running locally (installer from postgresql.org; on Windows use the default service install)
- Git (optional)
- *Optional:* a Gemini API key from Google AI Studio — **the app works fully without it** (rule-based extraction + database-driven assistant). See "AI features & configuration" below.

## Quick start

### 1. Create the PostgreSQL database

```bash
# Linux/macOS (adjust user if needed)
createdb ledgermind
# or: createdb -U postgres ledgermind

# Windows (PowerShell/cmd, with PostgreSQL bin on PATH):
createdb -U postgres ledgermind
# …or create a database named `ledgermind` in pgAdmin.
```

### 2. Backend setup

```bash
cd backend
python -m venv .venv

# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# Linux/macOS:
source .venv/bin/activate

pip install --upgrade pip
pip install -r requirements.txt
```

Copy the env template and edit it (`backend/.env`):

```bash
cp .env.example .env
```

Set at least:

```dotenv
DATABASE_URL=postgresql+psycopg2://ledgermind:your_password@localhost:5432/ledgermind
JWT_SECRET=change-me-to-a-long-random-string
GEMINI_API_KEY=            # optional — leave empty to run without Gemini
GEMINI_MODEL=gemini-2.0-flash
```

> Username/password in `DATABASE_URL` must match a PostgreSQL role that owns the `ledgermind` database. If you created the DB as user `postgres` without a password locally, use `postgresql+psycopg2://postgres@localhost:5432/ledgermind`.

Initialise tables + seed demo data (idempotent):

```bash
python scripts/seed_data.py
# creates: tables, system categories, demo user and ~6 months of sample transactions/invoices
```

Start the API:

```bash
uvicorn app.main:app --reload --port 8000
```

Verify: open <http://localhost:8000/api/v1/health> → `{"status": "ok", ...}`. Interactive API docs: <http://localhost:8000/docs>.

### 3. Frontend setup

```bash
cd frontend
npm install
cp .env.example .env     # VITE_API_BASE_URL=http://localhost:8000/api/v1
npm run dev
```

Open <http://localhost:5173>.

### 4. Log in

| Account | Meaning |
|---|---|
| `demo@ledgermind.ai` / `demo12345` | Demo user created by the seed script, with sample data |
| *Register page* | Create your own fresh account (starts empty) |

One-command setup alternatives: `scripts/setup.sh` (Linux/macOS) or `scripts/setup.ps1` (Windows PowerShell) create venvs, install deps and copy env templates.

## Daily run commands

```bash
# Terminal 1 — backend (from backend/, venv active)
uvicorn app.main:app --reload --port 8000

# Terminal 2 — frontend (from frontend/)
npm run dev
```

PostgreSQL must be running (Windows: PostgreSQL service; Linux: `sudo service postgresql start` or your distro equivalent; macOS: `brew services start postgresql@16`).

## Sample data to try

In `sample_data/`:

- `sample_bank_statement.csv` — import it on the **Bank Statements** page (8 rows; some lines will be auto-suggested as matches for seeded ledger entries)
- `sample_transactions.csv` — reference for the expected CSV format

The seed script also generates 4 sample invoice PDFs (in `data/uploads/…`) visible on the **Invoices** page: one approved/paid Zoho bill, one outstanding receivable (₹2,50,000), one overdue payable, and one awaiting your review.

To reseed from scratch: `python scripts/seed_data.py --reset`

## Tests

```bash
cd backend
python -m pytest tests/ -q
```

9 end-to-end tests (auth, categories, transactions + auto-categorisation, invoice upload→OCR-text extraction→duplicate→approval, statement import dedup, dashboard/assistant/exports, anomaly detection) run against a temporary SQLite database using the identical SQLAlchemy schema.

Frontend production check: `cd frontend && npm run build`.

## AI features & configuration (what is real, what is optional)

Everything below degrades honestly — the UI and `/api/v1/system/info` always tell you what is active:

| Capability | Without API keys / heavy deps | With setup |
|---|---|---|
| Digital PDF invoices | Embedded text extracted (PyMuPDF), fields parsed by rules | Same |
| Scanned PDFs / invoice photos | Clear message: install PaddleOCR (requirements) or correct manually — invoice still saveable/reviewable | PaddleOCR OCR (CPU) → extraction |
| Field extraction (vendor, GSTIN, dates, tax, total) | Deterministic regex rules, source shown as `rule_based` | + Gemini structured extraction when `GEMINI_API_KEY` set (LangChain → REST fallback), source shown as `gemini` |
| Categorisation | Keyword rules (transparent, 85% confidence) | + Scikit-learn TF-IDF/LogisticRegression trained **only on your confirmed categories**; retrain in Settings → shows measured hold-out accuracy |
| AI Assistant | Intent → database tool → templated answer with your real numbers (LangGraph graph when installed, same logic directly otherwise) | + Gemini rephrasing of the narrative (numbers unchanged) |
| Anomaly detection | Per-category z-score + global IQR rules with minimum-history guards; recurring fixed amounts (rent, salaries) are not flagged | Same |

Duplicate detection is real in three places: identical file checksum, same vendor+invoice+total, and identical ledger-entry hash (also blocks approving the same invoice twice).

## Environment variables

Backend (`backend/.env`), see `backend/.env.example`:

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | PostgreSQL URL, e.g. `postgresql+psycopg2://user:pass@localhost:5432/ledgermind`. If unset, a local SQLite file `data/ledgermind.db` is used so you can smoke-test without Postgres. |
| `JWT_SECRET` | Secret for login tokens — **change it** before real use |
| `GEMINI_API_KEY` | Optional Gemini key. Never set it in the frontend or commit it. |
| `GEMINI_MODEL` | Default `gemini-2.0-flash` |
| `OCR_LANG` | PaddleOCR language, default `en` |
| `MAX_UPLOAD_MB` | Upload size limit, default 25 |
| `CORS_ORIGINS` | Allowed frontend origins |

Frontend (`frontend/.env`): `VITE_API_BASE_URL=http://localhost:8000/api/v1`

## Project structure

```
LedgerMind-AI/
├── README.md
├── .env.example                  # root pointer to backend/.env.example
├── scripts/                      # setup.sh / setup.ps1 (one-time local setup)
├── sample_data/                  # sample statement CSVs to import/test
├── docs/00_SYSTEM_DESIGN.md      # original architecture blueprint
├── data/                         # runtime: uploads/, pages/, models/ (git-ignored contents)
├── backend/
│   ├── requirements.txt
│   ├── .env.example
│   ├── scripts/                  # init_db.py, seed_data.py
│   ├── app/
│   │   ├── main.py               # FastAPI app, lifespan, CORS, routers
│   │   ├── models.py             # User, Category, Document, Transaction, BankImport, Classification
│   │   ├── schemas.py            # Pydantic DTOs
│   │   ├── core/                 # config.py, database.py, security.py (JWT + PBKDF2)
│   │   ├── api/routes/           # auth, categories, transactions, documents,
│   │   │                         # statements, assistant, reports, system
│   │   └── services/             # ocr, extraction (Gemini/rules), categorization (sklearn),
│   │                             # anomaly, analytics (Pandas), statements, assistant (LangGraph)
│   └── tests/                    # pytest end-to-end suite
└── frontend/
    ├── package.json  vite.config.js  tailwind.config.js  postcss.config.js
    └── src/
        ├── main.jsx  App.jsx  index.css
        ├── context/AuthContext.jsx
        ├── services/api.js       # typed axios clients per domain
        ├── components/           # Layout (sidebar), ui (cards/badges/modals)
        ├── utils/format.js       # INR/date formatting
        └── pages/                # Landing, Login, Register, Dashboard, Invoices,
                                  # Expenses, Statements, Assistant, Reports, Settings
```

## API overview (`/api/v1`)

Auth: `POST /auth/register|login`, `GET/PATCH /auth/me`, `POST /auth/me/password` ·
Categories: CRUD `/categories` ·
Transactions: CRUD `/transactions`, `POST /transactions/categorize/suggest`, `POST /{id}/confirm` ·
Invoices: `POST/GET /documents`, `GET /{id}`, `GET /{id}/preview`, `PATCH /{id}`, `POST /{id}/approve|reprocess`, `DELETE /{id}` ·
Bank: `POST /imports/bank-statement`, `GET /statements/reconciliation`, `POST /statements/match` ·
Dashboard/analytics: `GET /dashboard` ·
Assistant: `POST /assistant/chat` ·
Reports: `GET /reports/monthly?month=YYYY-MM`, exports `/reports/export/transactions.csv|.xlsx`, `/reports/export/monthly.pdf` ·
System/ML: `GET /system/info`, `GET /ml/model-info`, `POST /ml/retrain` · Health: `GET /health`

Full interactive docs at `/docs` when the backend is running.

## Troubleshooting

**First step for any startup problem:** from `backend/` (venv active) run:

```bash
python scripts/doctor.py
```

It checks Python version, imports, `.env`/database connection and prints the exact fix for anything wrong.

**"Cannot reach the backend at http://localhost:8000/api/v1"** — the frontend is running but the API is not. Start the backend in a **second terminal** (`uvicorn app.main:app --reload --port 8000` from the `backend/` folder), then test <http://localhost:8000/api/v1/health> in your browser. If the backend terminal shows a database connection error, PostgreSQL is not running or `DATABASE_URL` in `backend/.env` is wrong — as a quick test, comment out `DATABASE_URL` (the app falls back to SQLite) and restart; if that works, fix PostgreSQL (start the service, `createdb ledgermind`, correct credentials) and uncomment it.

- **"Cannot reach the backend" in the UI** — start the API (`uvicorn app.main:app --reload --port 8000`) and confirm `VITE_API_BASE_URL` in `frontend/.env`.
- **Database connection error on startup** — check PostgreSQL is running, the `ledgermind` DB exists, and `DATABASE_URL` credentials are correct in `backend/.env`. As a shortcut you can temporarily delete `DATABASE_URL` to use SQLite.
- **PaddleOCR won't install** — use Python 3.11 (PaddlePaddle CPU wheels lag on newer versions). The app still processes digital PDFs and manual entry without it.
- **Port already in use** — stop the other process or run the API on `--port 8001` and update `VITE_API_BASE_URL` accordingly.
- **`createdb: command not found`** — add PostgreSQL's `bin` folder to PATH (Windows installer does this optionally), or create the DB in pgAdmin.

## Security notes

- Secrets live only in `backend/.env` (git-ignored). Never commit it, never put `GEMINI_API_KEY` in the frontend.
- Change `JWT_SECRET` from the default before storing real financial data.
- This is a local, single-machine app: bind to localhost for personal use; do not expose ports 8000/5173 to a network without adding your own auth/TLS.

## Development notes

- Processing invoices happens in a background task; the Invoices page polls until extraction finishes.
- Trained sklearn artifacts live in `data/models/` (joblib + metrics JSON) — delete them to reset the model.
- Schema evolution: models use portable SQLAlchemy types; there is no migration framework wired yet — for schema changes during development, back up your DB and re-seed, or add Alembic when you need migrations.
