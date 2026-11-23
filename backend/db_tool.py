"""Ferramenta de linha de comando do banco: criar, recriar, backup e restauração.

Uso (a partir da raiz do projeto):
    python backend/db_tool.py init                 cria o banco se ainda não existir
    python backend/db_tool.py reset                apaga e recria (schema.sql + seed.sql)
    python backend/db_tool.py dump  backup.sql     gera um backup em SQL
    python backend/db_tool.py restore backup.sql   restaura a partir de um backup
    python backend/db_tool.py hash  <senha>        gera o hash PBKDF2 de uma senha
"""
import argparse
import os
import sys
from pathlib import Path

import db

DEFAULT_DB = Path(os.environ.get("DB_PATH") or (db.BASE / "formacerta.db"))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--db", default=str(DEFAULT_DB), help="caminho do arquivo SQLite")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init")
    sub.add_parser("reset")
    d = sub.add_parser("dump"); d.add_argument("arquivo")
    r = sub.add_parser("restore"); r.add_argument("arquivo")
    h = sub.add_parser("hash"); h.add_argument("senha")
    args = parser.parse_args()

    if args.cmd == "init":
        print("banco criado" if db.ensure_db(args.db) else "banco já existe; nada a fazer", "->", args.db)
    elif args.cmd == "reset":
        db.reset_db(args.db); print("banco recriado ->", args.db)
    elif args.cmd == "dump":
        n = db.dump(args.db, args.arquivo); print(f"backup salvo ({n} comandos) ->", args.arquivo)
    elif args.cmd == "restore":
        db.restore(args.db, args.arquivo); print("banco restaurado ->", args.db)
    elif args.cmd == "hash":
        print(db.hash_password(args.senha))


if __name__ == "__main__":
    sys.exit(main())
