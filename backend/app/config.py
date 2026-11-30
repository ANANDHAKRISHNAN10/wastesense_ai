import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

UPLOAD_DIR = BASE_DIR / "uploads" / "review_images"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


def _resolve_database_url(raw_url: str) -> str:
    """Resolve relative sqlite paths and normalize postgres:// URLs for SQLAlchemy + psycopg."""
    sqlite_prefix = "sqlite:///./"
    if raw_url.startswith(sqlite_prefix):
        rel_path = raw_url[len(sqlite_prefix):]
        return f"sqlite:///{(BASE_DIR / rel_path).as_posix()}"
    if raw_url.startswith("postgres://"):
        return f"postgresql+psycopg://{raw_url[len('postgres://'):]}"
    if raw_url.startswith("postgresql://"):
        return f"postgresql+psycopg://{raw_url[len('postgresql://'):]}"
    return raw_url


DATABASE_URL = _resolve_database_url(
    os.getenv("DATABASE_URL", f"sqlite:///{(BASE_DIR / 'wastesense.db').as_posix()}")
)
JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "change-this-to-a-32-byte-random-hex-secret")
JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "60"))

DEFAULT_ADMIN_USER = os.getenv("ADMIN_USERNAME", "admin")
DEFAULT_ADMIN_PASS = os.getenv("ADMIN_PASSWORD", "wastesense123")
FIREBASE_PROJECT_ID = os.getenv("FIREBASE_PROJECT_ID", "wastesense-ai-web26").strip()
BIN_FULL_THRESHOLD_PCT = float(os.getenv("BIN_FULL_THRESHOLD_PCT", "85.0"))

_raw_origins = os.getenv("CORS_ORIGINS", "*").strip()
CORS_ORIGINS = [o.strip() for o in _raw_origins.split(",") if o.strip()] or ["*"]
