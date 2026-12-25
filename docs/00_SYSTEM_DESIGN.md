# LedgerMind AI — System Design Blueprint

**Status:** Design phase only. No code written yet. Implementation starts after approval.
**Mode:** Fully local. No Docker, no cloud, no deployment infrastructure.
**Stack:** Python · FastAPI · React · Tailwind CSS · PostgreSQL · PaddleOCR · Gemini API · LangChain · LangGraph · Scikit-learn · Pandas

---

## 1. System Architecture

LedgerMind AI is a **local, single-machine system** with three runtime processes:

| Process | Tech | Runs on | Role |
|---|---|---|---|
| Frontend dev server | React + Vite + Tailwind | `http://localhost:5173` | UI: dashboard, documents, ledger, analytics, anomalies, chat |
| Backend API | FastAPI (Uvicorn) | `http://localhost:8000` | REST API, file ingestion, AI pipeline orchestration |
| Database | PostgreSQL 16 (local service) | `localhost:5432` | All persistent structured data |

Data flow at a glance:

```
User uploads invoice/receipt/statement (PDF or image)
        │
        ▼
Frontend ──multipart──► FastAPI /documents
        │                      │
        │                      ├─► Validate file, SHA-256 dedup, store under data/uploads/
        │                      ├─► Render PDF pages → PNG (PyMuPDF)
        │                      ├─► PaddleOCR per page → text + bounding boxes + confidence
        │                      ├─► Gemini extraction (structured JSON, schema-validated)
        │                      ├─► Validation & normalization (Pandas/Pydantic: dates, currency, totals)
        │                      ├─► Promote to transactions (status = needs_review)
        │                      ├─► Categorization: rules → Scikit-learn classifier (as data grows)
        │                      └─► Anomaly detection: rules + IsolationForest / z-score
        │                      │
        │                      ▼
        └─── Dashboard / Ledger / Analytics / Anomalies ◄── PostgreSQL
                               ▲
                     Ask LedgerMind (chat)
                     LangGraph agent with read-only DB tools
```

### Key architectural decisions

1. **Two separate LangGraph graphs**
   - *Document Pipeline Graph* — a deterministic state machine that walks each document through ingestion → OCR → extraction → validation → categorization → anomaly detection, with retry/review branches.
   - *Chat Agent Graph* — conversational agent that answers questions ("How much did I spend on software last month?") by calling read-only tools over the database.
2. **No Celery/Redis.** Local single-user deployment uses FastAPI `BackgroundTasks` + pipeline-run records in the DB that the frontend polls. Simpler, zero extra infra. Limitation (single-process) is documented, not hidden.
3. **Raw AI output is always preserved.** OCR text, Gemini raw response, and parsed payload are stored verbatim (`ocr_results`, `extraction_runs`) before anything is promoted into clean ledger rows. Reprocessing never destroys evidence.
4. **Human-in-the-loop by design.** Nothing the AI produces goes straight to "confirmed". Extracted transactions land as `needs_review`; the user confirms/corrects in the UI. Corrections become training labels (`ai_classifications.is_accepted` + `audit_logs`), which is what makes the Scikit-learn model real instead of fake.
5. **Honest cold-start behaviour.** With no labelled data, categorization is rule-based only and every result records `method = rule_based`. The sklearn model is used only once enough confirmed samples exist, and its measured hold-out accuracy is stored as metadata. The UI always shows which method produced a category.
6. **Secrets stay local.** `GEMINI_API_KEY` and `DATABASE_URL` live only in `backend/.env` (git-ignored). The frontend never sees them. `backend/.env.example` documents variable names with placeholder values only.

---

## 2. Complete Folder Structure

```
LedgerMind-AI/
├── README.md                     # Run instructions (written incrementally per module)
├── .gitignore                    # Excludes .env, data/, venv, node_modules, model artifacts
├── docs/
│   └── 00_SYSTEM_DESIGN.md       # This blueprint
├── backend/
│   ├── .env.example              # Env var names + placeholders (real .env is git-ignored)
│   ├── requirements.txt          # Pinned after Phase 0 compatibility check
│   ├── scripts/
│   │   ├── check_env.py          # Cross-platform prerequisite checker (Python/Node/PG versions)
│   │   └── init_db.py            # Creates tables + seeds local user & system categories
│   ├── app/
│   │   ├── main.py               # FastAPI app factory, CORS, router mount
│   │   ├── core/
│   │   │   ├── config.py         # Pydantic settings from .env
│   │   │   ├── database.py       # Engine/session factory
│   │   │   ├── exceptions.py     # Consistent API error envelope
│   │   │   └── logging.py
│   │   ├── api/
│   │   │   ├── deps.py           # Shared dependencies (db session, pagination params)
│   │   │   └── v1/
│   │   │       ├── router.py
│   │   │       └── routes/
│   │   │           ├── health.py
│   │   │           ├── documents.py
│   │   │           ├── transactions.py
│   │   │           ├── categories.py
│   │   │           ├── analytics.py
│   │   │           ├── anomalies.py
│   │   │           ├── budgets.py
│   │   │           ├── chat.py
│   │   │           ├── exports.py
│   │   │           └── system.py
│   │   ├── models/               # SQLAlchemy models (one file per table group)
│   │   │   ├── user.py
│   │   │   ├── document.py       # documents, document_pages, ocr_results
│   │   │   ├── extraction.py     # extraction_runs, pipeline_runs
│   │   │   ├── transaction.py    # transactions, tags, transaction_tags
│   │   │   ├── category.py
│   │   │   ├── classification.py # ai_classifications
│   │   │   ├── anomaly.py
│   │   │   ├── budget.py
│   │   │   ├── insight.py
│   │   │   ├── chat.py           # chat_sessions, chat_messages
│   │   │   └── audit.py
│   │   ├── schemas/              # Pydantic request/response DTOs per domain
│   │   ├── repositories/         # Thin query layer over models (keeps routes lean)
│   │   ├── services/             # Business logic: document, transaction, analytics, export
│   │   ├── ai/
│   │   │   ├── pipeline/         # LangGraph document pipeline
│   │   │   │   ├── state.py      # PipelineState (TypedDict)
│   │   │   │   ├── graph.py      # Compiled graph wiring
│   │   │   │   └── nodes/        # ingest.py, ocr_node.py, extract_node.py,
│   │   │   │                       # validate_node.py, categorize_node.py,
│   │   │   │                       # anomaly_node.py, finalize_node.py
│   │   │   ├── ocr/
│   │   │   │   └── paddle_service.py
│   │   ├── extraction/
│   │   │   │   ├── gemini_service.py
│   │   │   │   ├── prompts.py    # Versioned prompt templates
│   │   │   │   └── schemas.py    # Structured-output Pydantic models
│   │   │   ├── normalization.py  # Pandas cleaning: dates, currency, amounts, dedup hash
│   │   │   ├── categorization/
│   │   │   │   ├── rules.py      # Keyword/vendor rules (cold-start)
│   │   │   │   ├── features.py   # TF-IDF feature builder
│   │   │   │   ├── classifier.py # Train/load/predict + joblib persistence
│   │   │   │   └── training.py   # Builds dataset from accepted classifications
│   │   │   ├── anomaly/
│   │   │   │   ├── detector.py   # IsolationForest + z-score
│   │   │   │   └── rules.py      # Duplicate, mismatch, round-amount, new-vendor checks
│   │   │   └── agent/            # LangGraph chat agent (later module)
│   │   │       ├── graph.py
│   │   │       ├── state.py
│   │   │       └── tools.py      # Read-only DB analytics tools
│   │   └── utils/                # files.py, hashing.py, money.py, dates.py
│   └── tests/
│       ├── conftest.py
│       ├── test_health.py
│       ├── test_categories.py
│       ├── test_transactions.py
│       ├── test_documents.py
│       ├── test_normalization.py
│       ├── test_categorization.py
│       └── fixtures/             # Labelled synthetic samples for unit tests ONLY
├── frontend/
│   ├── .env.example              # VITE_API_BASE_URL=http://localhost:8000/api/v1
│   ├── index.html
│   ├── package.json
│   ├── vite.config.ts            # Dev server on 5173, allows localhost only
│   ├── tsconfig.json
│   ├── tailwind.config.js
│   ├── postcss.config.js
│   └── src/
│       ├── main.tsx
│       ├── App.tsx               # Router + layout shell
│       ├── index.css             # Tailwind directives
│       ├── router.tsx
│       ├── types/                # domain.ts mirrors backend schemas
│       ├── services/             # apiClient.ts (axios), documentApi, transactionApi, ...
│       ├── hooks/                # React Query hooks wrappers
│       ├── components/
│       │   ├── layout/           # Sidebar, Header
│       │   ├── ui/               # StatusBadge, DataTable, Modal, Skeleton
│       │   ├── charts/           # CashflowChart, CategoryDonut, MonthlyBars (Recharts)
│       │   ├── documents/        # UploadDropzone, PipelineTimeline, ExtractionReview
│       │   └── transactions/     # TransactionTable, EditTransactionDrawer
│       ├── pages/
│       │   ├── DashboardPage.tsx
│       │   ├── DocumentsPage.tsx
│       │   ├── DocumentDetailPage.tsx
│       │   ├── TransactionsPage.tsx
│       │   ├── AnalyticsPage.tsx
│       │   ├── AnomaliesPage.tsx
│       │   ├── BudgetsPage.tsx
│       │   ├── CategoriesPage.tsx
│       │   ├── AskPage.tsx
│       │   └── SettingsPage.tsx
│       └── utils/                # formatters.ts (INR currency, dates), cn.ts
├── data/                         # Git-ignored local runtime data
│   ├── uploads/<document_id>/    # Original uploaded files
│   ├── pages/<document_id>/      # Rendered page PNGs for OCR/preview
│   ├── models/                   # Sklearn artifacts (joblib) + training metadata JSON
│   └── samples/                  # User-provided test invoices/receipts (real testing)
└── scripts/
    └── setup.ps1 / setup.sh      # One-time local setup (venv + pip install + npm install + DB create)
```

No Docker files anywhere in the project — by design.

---

## 3. PostgreSQL Database Schema

Design principles:
- UUID primary keys (`gen_random_uuid()`), `created_at` / `updated_at` on mutable tables.
- Money as `DECIMAL(18,2)` — never floats. Currency as ISO code (`INR` default).
- Status/type fields as `VARCHAR + CHECK` constraints (avoids painful PG enum migrations locally).
- Raw AI evidence (JSONB) is stored alongside promoted clean columns.
- Every AI decision that touches money keeps provenance: which model, which method, which confidence.

### Core tables

**users** — Phase 1 is single local user; table exists so auth can be added later without migration pain.
| Column | Type | Notes |
|---|---|---|
| id | UUID PK | |
| email | VARCHAR(255) UNIQUE NOT NULL | |
| display_name | VARCHAR(120) | |
| password_hash | VARCHAR(255) NULL | NULL in Phase 1 (no login); filled if auth added |
| created_at, updated_at | TIMESTAMPTZ | |

**documents** — one row per uploaded file.
| Column | Type | Notes |
|---|---|---|
| id | UUID PK | Also used as storage folder name |
| user_id | UUID FK → users | |
| original_filename | VARCHAR(500) | Client-side name |
| stored_path | VARCHAR(1000) | Relative to DATA_DIR, e.g. `uploads/<uuid>/original.pdf` |
| mime_type, file_size_bytes | VARCHAR / BIGINT | Validated on upload (PDF, PNG, JPEG) |
| checksum_sha256 | CHAR(64) | UNIQUE per user — duplicate uploads rejected/returned |
| doc_type | VARCHAR CHECK | `invoice, receipt, bank_statement, purchase_order, unknown` |
| status | VARCHAR CHECK | `pending, processing, completed, failed, needs_review` |
| counterparty_name | VARCHAR(255) NULL | Promoted from extraction (vendor/payer) |
| document_date, due_date | DATE NULL | Promoted + normalized |
| invoice_number | VARCHAR(120) NULL | |
| currency | CHAR(3) DEFAULT 'INR' | |
| subtotal, tax_amount, total_amount | DECIMAL(18,2) NULL | Promoted; validated |
| page_count | INT | |
| error_message | TEXT NULL | Last pipeline failure reason |
| uploaded_at, processed_at | TIMESTAMPTZ | |

Index: `(user_id, status)`, `(user_id, uploaded_at DESC)`, unique `(user_id, checksum_sha256)`.

**document_pages**
| id UUID PK · document_id FK CASCADE · page_number INT · image_path VARCHAR (rendered PNG) · width_px, height_px INT |
Unique `(document_id, page_number)`.

**ocr_results** — raw PaddleOCR evidence per page.
| id UUID PK · document_page_id FK · engine VARCHAR ('paddleocr') · engine_version VARCHAR · raw_text TEXT · blocks JSONB (lines + bbox + per-line confidence) · average_confidence NUMERIC(5,4) · created_at |

**extraction_runs** — every Gemini call, auditable and replayable.
| id UUID PK · document_id FK · provider VARCHAR ('gemini') · model_name VARCHAR · prompt_version VARCHAR · raw_response JSONB · parsed_payload JSONB · validation_status VARCHAR (`valid, invalid, retried_valid`) · confidence_score NUMERIC(5,4) NULL · token_usage JSONB · latency_ms INT · status VARCHAR · error_message TEXT · created_at |

**pipeline_runs** — one per processing attempt (supports reprocess history).
| id UUID PK · document_id FK · status VARCHAR (`queued, running, completed, failed, needs_review`) · current_stage VARCHAR · started_at, finished_at · stage_timings JSONB · model_versions JSONB (ocr/gemini/sklearn versions used) · error_message · created_at |

### Ledger tables

**categories**
| id UUID PK · user_id FK · name VARCHAR(120) · code VARCHAR(60) (slug) · kind VARCHAR CHECK (`income, expense`) · color VARCHAR(16) · icon VARCHAR(60) · is_system BOOLEAN · is_active BOOLEAN · description TEXT |
UNIQUE `(user_id, code)`. Seeded system categories: Revenue/Sales, Salary Received, Interest, Rent, Software & SaaS, Marketing, Travel, Fuel/Transport, Food & Dining, Utilities, Professional Services, Taxes & Fees, Office Supplies, Equipment, Other Income, Other Expense. Fully editable by the user.

**transactions** — the ledger itself. Written by manual entry, CSV import, or promotion from a document.
| Column | Type | Notes |
|---|---|---|
| id | UUID PK | |
| user_id | UUID FK | |
| document_id | UUID FK NULL | NULL for manual/CSV entries |
| extraction_run_id | UUID FK NULL | Provenance for AI-created rows |
| transaction_date | DATE NOT NULL | |
| description | VARCHAR(500) NOT NULL | |
| counterparty_name | VARCHAR(255) NULL | Vendor / payer / payee |
| kind | VARCHAR CHECK | `income, expense, transfer` |
| amount | DECIMAL(18,2) NOT NULL CHECK (amount >= 0) | Sign carried by `kind` |
| tax_amount | DECIMAL(18,2) NULL | |
| currency | CHAR(3) DEFAULT 'INR' | |
| category_id | UUID FK NULL | NULL = uncategorized |
| payment_method | VARCHAR(60) NULL | card, UPI, bank, cash… |
| reference_number | VARCHAR(120) NULL | UTR / txn ref / invoice no. |
| notes | TEXT NULL | |
| source | VARCHAR CHECK | `manual_entry, csv_import, ocr_document, bank_statement` |
| confidence_score | NUMERIC(5,4) NULL | Extraction confidence inherited |
| dedup_hash | CHAR(64) NULL | hash(user+date+amount+counterparty+reference); UNIQUE where not null — blocks double-posting |
| status | VARCHAR CHECK DEFAULT 'needs_review' | `draft, needs_review, confirmed` |
| created_at, updated_at | TIMESTAMPTZ | |

Indexes: `(user_id, transaction_date DESC)`, `(user_id, category_id, transaction_date)`, `(user_id, counterparty_name)`, `(user_id, status)`, GIN trigram on description if search grows.

**tags / transaction_tags** — many-to-many labels (`tag_id, transaction_id` composite PK).

**ai_classifications** — full history of categorization decisions = future training data.
| id UUID PK · transaction_id FK · predicted_category_id FK NULL · predicted_label VARCHAR · confidence NUMERIC(5,4) · method VARCHAR CHECK (`rule_based, sklearn, gemini, manual`) · model_version VARCHAR NULL · features_snapshot JSONB · is_accepted BOOLEAN NULL (set on user confirm/correct) · created_at |

**anomaly_detections**
| id UUID PK · transaction_id FK · anomaly_type VARCHAR (`duplicate, amount_mismatch, unusual_amount, unusual_category_spend, large_round_amount, new_counterparty_large, missing_tax`) · severity VARCHAR (`low, medium, high`) · score NUMERIC(8,4) · model_name VARCHAR (`rule, isolation_forest, zscore`) · explanation TEXT · evidence JSONB (numbers actually used) · status VARCHAR (`open, acknowledged, dismissed, confirmed`) · detected_at, reviewed_at |

**budgets** — created in its own module, schema fixed now.
| id UUID PK · user_id FK · category_id FK · period VARCHAR (`monthly, quarterly, yearly`) · period_key VARCHAR (`2026-07`) · limit_amount DECIMAL(18,2) · currency CHAR(3) · notes |
UNIQUE `(user_id, category_id, period, period_key)`. Progress is computed live from transactions, never stored.

**insights** (optional module) — generated findings: spending spikes, vendor concentration, recurring subscriptions.
| id · user_id · insight_type · title · description · severity · payload JSONB · is_read · generated_at |

**chat_sessions / chat_messages** — for the LangGraph Ask agent.
| sessions: id · user_id · title · created_at |
| messages: id · session_id FK · role (`user, assistant, tool`) · content TEXT · tool_calls JSONB · referenced_transaction_ids JSONB · created_at |

**audit_logs** — every human correction to money data.
| id · user_id · entity_type · entity_id · action (`create, update, category_change, confirm, delete`) · old_value JSONB · new_value JSONB · created_at |

### Explicitly deferred (schema reserved, built in later modules)
- `transaction_line_items` — Phase 1 stores invoice line items inside `extraction_runs.parsed_payload`. A dedicated table is added only if line-level analytics is approved later.
- Auth/session tables — added only if login is approved beyond the single local user.

---

## 4. Backend API Design

Base URL: `http://localhost:8000/api/v1` · All responses JSON · Consistent error envelope:
`{ "error": { "code": "VALIDATION_ERROR", "message": "...", "details": {...} } }`
Pagination: `?page=1&limit=25&sort=-transaction_date` → `{ items, total, page, limit, pages }`.

| Domain | Method & Path | Purpose |
|---|---|---|
| Health | `GET /health` | Liveness + DB connectivity check |
| System | `GET /system/info` | Local diagnostics: DB status, OCR loaded?, Gemini configured? (never returns keys), sklearn model version + measured accuracy |
| Documents | `POST /documents` | Multipart upload → creates document + pipeline run, kicks off background processing. Re-uploading same checksum returns the existing document with `duplicate: true` |
| | `GET /documents?status=&doc_type=&search=` | Filterable list |
| | `GET /documents/{id}` | Document + promoted fields + pipeline status |
| | `GET /documents/{id}/preview` | Serves stored original/rendered page locally |
| | `GET /documents/{id}/ocr` | OCR text/blocks per page |
| | `GET /documents/{id}/extraction` | Latest extraction run (parsed payload + validation issues) |
| | `POST /documents/{id}/reprocess` | New pipeline run from ingestion stage |
| | `DELETE /documents/{id}` | Removes DB rows + local files |
| Pipeline | `GET /pipeline-runs?document_id=` · `GET /pipeline-runs/{id}` | Frontend polls stage/status while processing |
| Transactions | `POST /transactions` | Manual entry |
| | `GET /transactions?from=&to=&kind=&category_id=&counterparty=&status=&anomaly=true&search=` | Ledger with full filtering |
| | `GET /transactions/{id}` | Includes classification + anomaly history |
| | `PATCH /transactions/{id}` | Edit amount/date/category/etc (writes audit log; category change records `is_accepted` training signal) |
| | `POST /transactions/{id}/confirm` | `needs_review → confirmed` |
| | `DELETE /transactions/{id}` | |
| Categories | `GET/POST/PATCH/DELETE /categories` | CRUD; system defaults seeded by init script, deletable only if unused |
| Analytics | `GET /analytics/dashboard` | Income/expense/net (this month vs last), counts, recent anomalies |
| | `GET /analytics/cashflow?granularity=day\|week\|month&from=&to=` | Time series for Pandas aggregation |
| | `GET /analytics/by-category?from=&to=` | Category totals + shares |
| | `GET /analytics/top-counterparties?limit=10` | Vendor concentration |
| Anomalies | `GET /anomalies?severity=&status=` · `GET /anomalies/{id}` · `PATCH /anomalies/{id}/review` | Review queue: acknowledge / dismiss / confirm |
| Budgets | `GET/POST/PATCH/DELETE /budgets` · `GET /budgets/{id}/progress` | CRUD + live spent-vs-limit |
| Chat | `POST /chat/sessions` · `GET /chat/sessions` · `GET /chat/sessions/{id}/messages` · `POST /chat/sessions/{id}/messages` | LangGraph agent; response includes referenced transaction IDs so UI can link evidence |
| ML | `POST /ml/retrain` · `GET /ml/model-info` | Manual retrain trigger + metrics (from accepted classifications only) |
| Exports | `GET /exports/transactions.csv?filters…` | Pandas-generated CSV of current filter set |
| Import | `POST /imports/csv` | Bank-statement CSV import → transactions as `needs_review` (Phase 2 document type; PDF statements handled via OCR pipeline) |

Auth note: Phase 1 has **no login** (single local user seeded by `init_db.py`). Every query is still scoped by `user_id` through a dependency, so adding auth later touches one place.

---

## 5. AI Processing Pipeline

Implemented as a **LangGraph state machine**. State (`PipelineState`) carries: `document_id, page_ids, ocr_texts, extraction, validation_issues, transaction_ids, classifications, anomalies, current_stage, retry_count, errors`. Each node writes its stage timing + status to `pipeline_runs`.

```
INGEST ─► RENDER_PAGES ─► OCR ─► EXTRACT ─► VALIDATE ─► PROMOTE ─► CATEGORIZE ─► ANOMALY_SCAN ─► FINALIZE
   │            │           │         │            │                                │
   │            │           │         │            └─ totals mismatch → needs_review + anomaly
   │            │           │         └─ schema fail → retry ×1 with correction prompt → still failing → failed (evidence kept)
   │            │           └─ avg confidence < threshold → flag pages low_quality (Gemini vision fallback in later module)
   │            └─ images pass through as-is
   └─ mime/size validation, SHA-256 dedup, store files, create pipeline_run
```

1. **Ingestion** — validate MIME (PDF/PNG/JPEG) + size cap (env-configurable, default 25 MB); SHA-256 checksum; duplicate → return existing document, no reprocessing; store under `data/uploads/<document_id>/`.
2. **Page rendering** — PyMuPDF renders each PDF page to PNG at ~200 DPI under `data/pages/<document_id>/`. Images used directly. Page count recorded.
3. **OCR (PaddleOCR)** — English model (`OCR_LANG=en`; config allows adding more later on capable hardware). Per page: full text, line blocks with bounding boxes, per-line + average confidence → `ocr_results`. CPU inference; first run downloads models (~100 MB) into the local env.
4. **Gemini extraction (LangChain `ChatGoogleGenerativeAI`)** — versioned prompt (`prompts.py`, `prompt_version` stored per run) sends OCR text and demands structured JSON matching a strict Pydantic schema: `doc_type, counterparty, dates, invoice_number, currency, subtotal, tax, total, payment_method, line_items[]`. One automatic retry with the validation error fed back. Raw + parsed responses, token usage, latency all persisted. Model name from `.env` (`GEMINI_MODEL`) — swappable without code changes. Key never leaves the backend.
5. **Validation & normalization (Pandas + Pydantic)** — parse dates (multiple formats → ISO `DATE`), normalize currency (default INR), quantize money to 2dp with `Decimal`, check `subtotal + tax ≈ total` (tolerance ₹1.00 — mismatch flags `needs_review` + `amount_mismatch` anomaly), build `dedup_hash`, reject impossible values (negative totals, future dates beyond tolerance → review flags, not silent fixes).
6. **Promotion** — invoice/receipt → one transaction (Phase 1 granularity; line items remain in extraction JSON). Bank statement via CSV import → many transactions. Status always starts `needs_review` — a human confirms in the UI.
7. **Categorization (hybrid, honest)**
   - Step 1: deterministic rules (vendor/keyword matching, e.g. "AWS/Amazon Web Services → Software & SaaS").
   - Step 2: Scikit-learn classifier — TF-IDF (word+char n-grams over counterparty + description) → Logistic Regression (probabilities = usable confidence). Trained **only** on user-accepted classifications. Used only when training data meets minimums (≥5 samples/class, ≥3 classes); otherwise rules-only and results say so.
   - Thresholds: confidence ≥ 0.80 auto-suggest + eligible for one-click confirm; 0.50–0.80 shown as suggestion; < 0.50 left uncategorized for manual pick. Every decision logged to `ai_classifications` with method + model version.
   - Retraining: manual `POST /ml/retrain` or CLI script; artifact saved via joblib to `data/models/` with hold-out accuracy metadata.
8. **Anomaly detection (Scikit-learn + rules)**
   - Rules (always on): duplicate `dedup_hash`, total mismatch, large round amounts, first-time counterparty above threshold, missing tax where category normally has tax.
   - Statistical per category: z-score when n ≥ 10; IsolationForest when n ≥ 30 (amount + day-of-week + category-spend-share features). Below minimums, detector reports "insufficient history" — never invents a score.
   - Output: typed anomaly rows with severity, score, and an `evidence` JSONB containing the exact numbers used. Plain-English explanation is templated from that evidence (no LLM paraphrasing of numbers in Phase 1 — prevents hallucinated figures).
9. **Human review loop** — UI confirm/edit writes `audit_logs` + sets `ai_classifications.is_accepted`. This is the training-signal flywheel; retraining improves future suggestions measurably.
10. **Chat agent (separate LangGraph graph, later module)** — nodes: `classify_intent → plan_tool_calls → execute_readonly_tools → compose_answer`. Tools are typed Python functions wrapping repository queries (totals by period/category, top vendors, anomaly list, specific transaction lookup). The agent can only read; answers cite `transaction_ids` for UI linking. No free-form SQL generation — tools are fixed and testable.

Failure behaviour at every stage: stage error recorded on `pipeline_runs` + `documents.error_message`, raw evidence preserved, document marked `failed`/`needs_review` with a human-readable reason. Reprocess button re-runs from ingestion safely (idempotent promotion via `dedup_hash`).

---

## 6. Frontend Page Structure

React Router pages; TanStack Query for all server state (no hand-rolled fetch caching); one typed axios service per domain.

| Page (route) | Contents | Wired to |
|---|---|---|
| **Dashboard** `/` | KPI cards (income/expense/net this month, vs last month), cashflow area chart, category donut, budget progress bars, recent documents, open anomalies | `/analytics/dashboard`, `/analytics/cashflow`, `/analytics/by-category` |
| **Documents** `/documents` | Dropzone upload (drag & drop, multi-file), filterable table with status badges, pipeline progress while processing | `POST/GET /documents`, `/pipeline-runs/{id}` polling |
| **Document detail** `/documents/:id` | Page image preview, tabs: Extracted fields (editable review form) · OCR text · Raw extraction JSON · Pipeline timeline | `/documents/{id}`, `/ocr`, `/extraction`, `/reprocess` |
| **Transactions (Ledger)** `/transactions` | Filter bar (date range, kind, category, counterparty, status, anomaly-only, search), table, edit drawer, category picker showing AI suggestion + confidence + method, confirm button, CSV export | `/transactions`, `/exports/transactions.csv` |
| **Analytics** `/analytics` | Monthly income vs expense bars, category breakdown table, top counterparties, large-transaction list | `/analytics/*` |
| **Anomalies** `/anomalies` | Severity-grouped review queue, evidence numbers, acknowledge/dismiss/confirm actions | `/anomalies` |
| **Budgets** `/budgets` | Monthly limits per category with live progress | `/budgets` (later module) |
| **Ask LedgerMind** `/ask` | Chat UI, session list, answers with linked transaction chips | `/chat/*` (later module) |
| **Categories** `/categories` | CRUD list with kind, colour, usage counts | `/categories` |
| **Settings** `/settings` | System status (DB ✓, OCR loaded, Gemini configured, sklearn model version + accuracy), data folder info — read-only diagnostics, no secrets shown | `/system/info`, `/ml/model-info` |

Shared components: sidebar layout, KPI card, status badge, data table, charts (Recharts), upload dropzone, pipeline timeline, transaction edit drawer. Currency formatting via `Intl.NumberFormat('en-IN', …)` (₹, lakh grouping).

---

## 7. Dependencies & Installation Requirements

### System prerequisites (local machine)
| Requirement | Version | Why |
|---|---|---|
| Python | **3.11.x** | PaddlePaddle CPU wheels are most reliable on 3.11; 3.12+ support lags — pin 3.11 |
| Node.js + npm | 20 LTS | Vite/React toolchain |
| PostgreSQL | 16 | Local service; database `ledgermind` |
| Git | any recent | Version control (local repo) |
| Gemini API key | — | From Google AI Studio; stored only in `backend/.env` |
| Hardware | 8 GB RAM min / 16 GB recommended, ~3 GB free disk | PaddleOCR models + venv + node_modules; CPU-only inference is fine |

Windows, Linux both supported (macOS possible but PaddleOCR CPU wheel quirks — will confirm your OS at approval). First-time PaddleOCR model download (~100 MB) and Gemini calls need internet; everything else runs offline-capable locally.

### Python dependencies (`backend/requirements.txt`, exact pins fixed during Phase 0 install test)
| Package | Purpose |
|---|---|
| fastapi, uvicorn[standard] | API + local dev server |
| python-multipart | File upload parsing |
| pydantic v2, pydantic-settings | Schemas + `.env` config |
| sqlalchemy, psycopg2-binary | ORM + PostgreSQL driver |
| alembic | Schema migrations (introduced at first schema evolution; Phase 0 uses create-all via init script) |
| pandas, numpy | Normalization, analytics aggregations, CSV export/import |
| scikit-learn | TF-IDF + LogisticRegression classifier, IsolationForest |
| paddleocr, paddlepaddle (CPU) | OCR engine |
| PyMuPDF | PDF page rendering |
| Pillow | Image handling |
| langchain, langchain-google-genai, langgraph | Gemini integration + both AI graphs |
| joblib | Persist sklearn artifacts (ships with sklearn) |
| openpyxl | Excel export (later module, optional) |
| pytest, httpx | Backend tests (TestClient) |

### Frontend dependencies (`frontend/package.json`)
react, react-dom, vite, typescript · tailwindcss, postcss, autoprefixer · react-router-dom · axios · @tanstack/react-query · recharts · lucide-react (icons) · date-fns

### Local environment variables (documented in `.env.example` files, real values only in git-ignored `.env`)
Backend: `DATABASE_URL`, `GEMINI_API_KEY`, `GEMINI_MODEL`, `DATA_DIR`, `OCR_LANG`, `MAX_UPLOAD_MB`, `CORS_ORIGINS=http://localhost:5173`, `APP_ENV=local`
Frontend: `VITE_API_BASE_URL=http://localhost:8000/api/v1`

### Run model (per module, after approval)
- Backend: `uvicorn app.main:app --reload --port 8000`
- Frontend: `npm run dev` (port 5173)
- Database: local PostgreSQL service; `python scripts/init_db.py` creates tables + seeds.

---

## 8. Development Roadmap — one module at a time, test gate before moving on

Each module ends with: working code + tests/manual verification + run commands + report. **No module starts until the previous passes its test gate and you give the go-ahead.**

| Module | Deliverables | Test gate |
|---|---|---|
| **M0 — Local foundation** | Folder skeleton per §2, `.env.example` files, `check_env.py`, venv + both installs with pinned versions, uvicorn/Vite/Postgres verified, `/health` endpoint, frontend shell showing API health | All three processes run locally; versions printed and compatible (esp. PaddleOCR on your Python) |
| **M1 — Database layer** | SQLAlchemy models for core tables (users, documents, pages, ocr, extraction, pipeline, categories, transactions, tags, classifications, anomalies, audit), `init_db.py` + seed local user & system categories, Alembic decision point | Tables exist in `psql \dt`; seeding is idempotent (safe to re-run) |
| **M2 — Backend API core** | Config, error envelope, pagination; Categories CRUD; Transactions manual CRUD + confirm; audit logging; pytest suite | pytest green; curl create/list/patch flow works against real Postgres |
| **M3 — Frontend shell + first pages** | Layout/sidebar/routing, API client + React Query wiring, Categories page, Transactions page (create/edit drawer) — no fake data, only real API data | `npm run build` passes; categories/transactions CRUD fully usable in browser |
| **M4 — Document ingestion** | Upload endpoint (validation, checksum dedup, storage), PyMuPDF page rendering, pipeline-run records, Documents page + dropzone, status polling | Upload a real invoice PDF + PNG; duplicates detected; pages rendered and previewable |
| **M5 — OCR service** | PaddleService (lazy model load), OCR node in pipeline graph, results persisted, OCR tab in document detail | Your sample invoice OCRs correctly; confidence displayed; timings logged |
| **M6 — Gemini extraction** | Versioned prompts, structured-output schema, retry-on-invalid, extraction_runs persistence, promoted document fields, extraction review form (edit + save writes back/promotes) | Your 2–3 sample documents extract to correct JSON; totals mismatch correctly flags |
| **M7 — Normalization & promotion** | Pandas/Pydantic normalization, `dedup_hash`, promotion to transactions as `needs_review`, ledger review/confirm flow end-to-end | Unit tests for date/currency/mismatch cases; uploaded invoice becomes a reviewable ledger row |
| **M8 — Categorization** | Rules engine, TF-IDF features, training pipeline from accepted classifications, classifier node + thresholds, method/confidence shown in UI, `/ml/retrain` + model-info | Held-out accuracy measured and reported; rules-only behaviour verified with empty training set |
| **M9 — Anomaly detection** | Rule checks, z-score + IsolationForest with minimum-sample guards, evidence payloads, Anomalies page with review actions | Synthetic outlier fixtures detected; no scores produced below minimum history (verified) |
| **M10 — Analytics & exports** | Dashboard/analytics endpoints (Pandas aggregations), Dashboard + Analytics pages with real charts, CSV export, CSV bank-statement import | Numbers cross-checked against SQL queries; export matches ledger filters |
| **M11 — LangGraph chat agent** | Chat graph + read-only tools, sessions/messages persistence, Ask page with transaction citations | Test questions answered with correct figures traced to transactions; agent cannot mutate data |
| **M12 — Budgets, insights & hardening** | Budgets CRUD + progress, insight generation (spikes/concentration), logging polish, README runbook, full test pass | End-to-end local demo: upload → OCR → extract → review → categorize → dashboard → ask |

### Known constraints (stated now, not discovered later)
- PaddleOCR on CPU: a few seconds per page — acceptable locally, shown as pipeline progress.
- Gemini extraction needs internet + API key and has per-call latency/cost; every call is logged with token usage.
- Scanned quality matters: blurry/skewed photos degrade OCR (low-confidence flagging + manual review is the mitigation, already in design).
- Bank-statement **PDF** tables are the hardest extraction case; CSV import is the reliable Phase-1 path for statements, PDF statements ride the OCR pipeline best-effort.
- BackgroundTasks = single-process processing; fine for local single-user, documented limitation.

---

## Decisions needed from you before M0 (implementation will not start without your approval)

1. **Your OS** (Windows / Linux / macOS) and confirm **Python 3.11** availability.
2. **Frontend tooling:** Vite + React + TypeScript (recommended) — approve or specify otherwise.
3. **Single local user, no login in Phase 1** — approve, or request auth now.
4. **Phase-1 document scope:** invoices/receipts as PDF/images via OCR pipeline; bank statements via CSV import (PDF statements best-effort). Approve or adjust.
5. **Gemini:** confirm you can create an API key locally (Google AI Studio) — the key itself goes only into `backend/.env`, never into chat or git.
6. **Roadmap order** (§8) — approve as-is or reshuffle priorities (e.g. chat agent earlier).

**Reply with approval or changes on the above, and implementation begins at Module M0.**
