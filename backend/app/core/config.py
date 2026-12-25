"""Central configuration. All secrets come from environment / backend/.env only."""
import os
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[2]          # backend/
PROJECT_ROOT = BACKEND_DIR.parent                          # LedgerMind-AI/
DATA_DIR = Path(os.getenv("DATA_DIR", str(PROJECT_ROOT / "data")))


def _load_dotenv(path: Path) -> None:
    """Minimal .env loader (avoids a hard dependency on python-dotenv in tests)."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv(BACKEND_DIR / ".env")

# Re-read after dotenv so DATA_DIR env override in .env also works.
DATA_DIR = Path(os.getenv("DATA_DIR", str(PROJECT_ROOT / "data")))
UPLOAD_DIR = DATA_DIR / "uploads"
PAGES_DIR = DATA_DIR / "pages"
MODELS_DIR = DATA_DIR / "models"
for _d in (UPLOAD_DIR, PAGES_DIR, MODELS_DIR):
    _d.mkdir(parents=True, exist_ok=True)

# PostgreSQL is the intended production database, e.g.:
#   postgresql+psycopg2://ledgermind:password@localhost:5432/ledgermind
# If DATABASE_URL is unset we fall back to a local SQLite file so the app
# still boots for a first smoke-test. The schema is identical either way.
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    f"sqlite:///{(DATA_DIR / 'ledgermind.db').as_posix()}",
)
DATABASE_KIND = "postgresql" if DATABASE_URL.startswith("postgresql") else "sqlite"

JWT_SECRET = os.getenv("JWT_SECRET", "dev-insecure-secret-change-in-production")
JWT_ALGORITHM = "HS256"
JWT_EXPIRE_DAYS = 7

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")

OCR_LANG = os.getenv("OCR_LANG", "en")
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "25"))

CORS_ORIGINS = [
    o.strip() for o in os.getenv(
        "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
    ).split(",") if o.strip()
]

JWT_USING_DEFAULT_SECRET = os.getenv("JWT_SECRET", "") == ""
