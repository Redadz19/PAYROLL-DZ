"""First-run PostgreSQL provisioning helpers for PAYROLL DZ.

The application never embeds a database password. The administrator supplies
the existing postgres superuser password during first-run setup.
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path

import psycopg
from psycopg import sql

APP_DIR = Path(os.getenv("APPDATA", Path.home())) / "PAYROLL DZ"
ENV_FILE = APP_DIR / ".env"
SCHEMA_FILE = Path(__file__).resolve().parent.parent / "database" / "schema.sql"


def find_psql() -> Path | None:
    found = shutil.which("psql")
    if found:
        return Path(found)
    roots = (Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "PostgreSQL",)
    for root in roots:
        if root.exists():
            candidates = sorted(root.glob("*/bin/psql.exe"), reverse=True)
            if candidates:
                return candidates[0]
    return None


def database_exists(host: str, port: int, admin_user: str, admin_password: str) -> bool:
    with psycopg.connect(host=host, port=port, dbname="postgres",
                         user=admin_user, password=admin_password,
                         connect_timeout=5) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", ("payroll_dz",))
            return cur.fetchone() is not None


def provision_database(host: str, port: int, admin_user: str, admin_password: str,
                       app_password: str, organization_name: str) -> str:
    """Create least-privilege app role, database, schema and first organization."""
    if not all((host.strip(), admin_user.strip(), admin_password, app_password, organization_name.strip())):
        raise ValueError("يرجى ملء جميع حقول إعداد قاعدة البيانات.")

    with psycopg.connect(host=host, port=port, dbname="postgres",
                         user=admin_user, password=admin_password,
                         connect_timeout=8, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", ("payroll_app",))
            if cur.fetchone():
                cur.execute(sql.SQL("ALTER ROLE {} WITH LOGIN PASSWORD {}").format(
                    sql.Identifier("payroll_app"), sql.Literal(app_password)))
            else:
                cur.execute(sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(
                    sql.Identifier("payroll_app"), sql.Literal(app_password)))
            cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", ("payroll_dz",))
            if not cur.fetchone():
                cur.execute(sql.SQL("CREATE DATABASE {} OWNER {}").format(
                    sql.Identifier("payroll_dz"), sql.Identifier("payroll_app")))

    schema = SCHEMA_FILE.read_text(encoding="utf-8")
    # The application owns its database and creates its own tables. Do not
    # leave application tables owned by the postgres superuser.
    with psycopg.connect(host=host, port=port, dbname="payroll_dz",
                         user="payroll_app", password=app_password,
                         connect_timeout=8) as conn:
        with conn.cursor() as cur:
            cur.execute(schema)
            cur.execute(
                "INSERT INTO organizations (legal_name, trade_name) VALUES (%s, %s) RETURNING id",
                (organization_name.strip(), organization_name.strip()),
            )
            organization_id = str(cur.fetchone()[0])

    APP_DIR.mkdir(parents=True, exist_ok=True)
    env_text = "\n".join((
        f"DB_HOST={host.strip()}",
        f"DB_PORT={int(port)}",
        "DB_NAME=payroll_dz",
        "DB_USER=payroll_app",
        f"DB_PASSWORD={_env_quote(app_password)}",
        f"ORGANIZATION_ID={organization_id}",
        "APP_LANGUAGE=ar",
        "",
    ))
    ENV_FILE.write_text(env_text, encoding="utf-8")
    try:
        os.chmod(ENV_FILE, 0o600)
    except OSError:
        pass
    return organization_id


def _env_quote(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "") + '"'
