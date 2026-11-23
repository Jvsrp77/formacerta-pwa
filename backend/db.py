"""Acesso ao banco SQLite do FormaCerta AI: conexão, criação, dump, restauração e senhas."""
import hashlib
import hmac
import os
import secrets
import sqlite3
from pathlib import Path

BASE = Path(__file__).resolve().parent
PBKDF2_ITERATIONS = 600_000


def find_sql_dir():
    """Acha banco-de-dados/ ao lado do backend (repositório) ou um nível acima (pacote ZIP)."""
    for candidate in (BASE.parent / "banco-de-dados", BASE.parent.parent / "banco-de-dados"):
        if (candidate / "schema.sql").is_file():
            return candidate
    raise FileNotFoundError("Pasta banco-de-dados/ com schema.sql não encontrada.")


def connect(path):
    conn = sqlite3.connect(str(path), timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _has_tables(path):
    if not Path(path).is_file():
        return False
    conn = connect(path)
    try:
        return conn.execute("SELECT count(*) FROM sqlite_master WHERE type = 'table' AND name = 'usuarios'").fetchone()[0] > 0
    finally:
        conn.close()


def init_db(path, with_seed=True):
    """Cria as tabelas (schema.sql) e, opcionalmente, os dados de teste (seed.sql)."""
    sql_dir = find_sql_dir()
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = connect(path)
    try:
        conn.executescript((sql_dir / "schema.sql").read_text(encoding="utf-8"))
        if with_seed:
            conn.executescript((sql_dir / "seed.sql").read_text(encoding="utf-8"))
        conn.commit()
    finally:
        conn.close()


def ensure_db(path):
    """Cria o banco no primeiro uso; não mexe em um banco que já existe."""
    if not _has_tables(path):
        if Path(path).exists():
            Path(path).unlink()
        init_db(path)
        return True
    return False


def reset_db(path):
    """Apaga o arquivo do banco e recria a partir de schema.sql + seed.sql."""
    p = Path(path)
    if p.exists():
        p.unlink()
    init_db(path)


def dump(path, out_file):
    """Gera um backup em SQL puro (restaurável com restore)."""
    conn = connect(path)
    try:
        lines = list(conn.iterdump())
    finally:
        conn.close()
    header = "-- Backup do banco FormaCerta AI (SQLite). Restaurar: python backend/db_tool.py restore <arquivo>\n"
    Path(out_file).write_text(header + "\n".join(lines) + "\n", encoding="utf-8")
    return len(lines)


def restore(path, sql_file):
    """Recria o banco a partir de um backup SQL. O banco atual é substituído."""
    script = Path(sql_file).read_text(encoding="utf-8")
    p = Path(path)
    if p.exists():
        p.unlink()
    p.parent.mkdir(parents=True, exist_ok=True)
    conn = connect(path)
    try:
        # O dump ordena as tabelas por nome, então filhos podem vir antes dos pais:
        # desliga as chaves estrangeiras durante a carga e confere tudo no final.
        conn.execute("PRAGMA foreign_keys = OFF")
        conn.executescript(script)
        violations = conn.execute("PRAGMA foreign_key_check").fetchall()
        if violations:
            raise ValueError(f"Backup inconsistente: {len(violations)} violações de chave estrangeira.")
        conn.commit()
    finally:
        conn.close()


# ───────── senhas ─────────
def hash_password(password, salt_hex=None):
    salt = bytes.fromhex(salt_hex) if salt_hex else secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password, stored):
    try:
        scheme, iterations, salt_hex, digest_hex = stored.split("$")
        if scheme != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), int(iterations))
        return hmac.compare_digest(digest.hex(), digest_hex)
    except (ValueError, TypeError):
        return False


def token_hash(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
