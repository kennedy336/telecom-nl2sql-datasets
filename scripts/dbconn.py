"""Connexions à la base télécom de démonstration (lit telecom_db/db.env)."""
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = ROOT / "telecom_db" / "db.env"


def load_env() -> dict:
    env = {}
    for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            env[key.strip()] = value.strip()
    return env


def connect(role: str = "readonly", dbname: str | None = None, autocommit: bool = False):
    """role: 'admin', 'owner' ou 'readonly'."""
    env = load_env()
    user = env[f"{role.upper()}_USER"]
    password = env[f"{role.upper()}_PASSWORD"]
    return psycopg.connect(
        host=env["PGHOST"],
        port=int(env["PGPORT"]),
        dbname=dbname or env["PGDATABASE"],
        user=user,
        password=password,
        autocommit=autocommit,
        connect_timeout=5,
    )
