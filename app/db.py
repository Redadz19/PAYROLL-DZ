from psycopg import connect
from .settings import database_config

def get_connection():
    return connect(**database_config())

def test_connection():
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute("SELECT 1")
        return cur.fetchone()[0] == 1
