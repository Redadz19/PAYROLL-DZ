import os
from pathlib import Path
from dotenv import load_dotenv

APP_CONFIG_DIR = Path(os.getenv("APPDATA", Path.home())) / "PAYROLL DZ"
ENV_FILE = APP_CONFIG_DIR / ".env"
# Prefer per-user configuration (writable without administrator rights).
load_dotenv(ENV_FILE if ENV_FILE.exists() else Path(".env"))

APP_LANGUAGE = os.getenv("APP_LANGUAGE", "ar")
ORGANIZATION_ID = os.getenv("ORGANIZATION_ID", "").strip()


def database_config():
    return {
        "host": os.getenv("DB_HOST", "127.0.0.1"),
        "port": int(os.getenv("DB_PORT", "5432")),
        "dbname": os.getenv("DB_NAME", "payroll_dz"),
        "user": os.getenv("DB_USER", "payroll_app"),
        "password": os.getenv("DB_PASSWORD", ""),
        "connect_timeout": 5,
    }
