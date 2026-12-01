import os
from dotenv import load_dotenv

load_dotenv()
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
