"""Servidor do FormaCerta AI: entrega o frontend e a API REST sobre SQLite.

Usa somente a biblioteca padrão do Python (3.9+). Iniciar a partir da raiz do projeto:
    python backend/app.py                 http://localhost:8000
    python backend/app.py --port 8100     outra porta
    python backend/app.py --reset-db      recria o banco com os dados de teste
"""
import argparse
import json
import os
import re
import secrets
import sys
import threading
import time
import traceback
from contextlib import closing
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

import db

ROOT = db.BASE.parent                       # raiz do frontend (index.html, css/, js/)
STATIC_FILES = {"index.html", "manifest.json", "service-worker.js", "icon-192.png", "icon-512.png"}
STATIC_DIRS = {"css", "js", "videos"}       # somente estas pastas são publicadas
MIME = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
        ".json": "application/json; charset=utf-8", ".png": "image/png", ".svg": "image/svg+xml", ".ico": "image/x-icon",
        ".mp4": "video/mp4", ".webm": "video/webm"}
MAX_BODY = 1_000_000
LOGIN_WINDOW, LOGIN_MAX_FAILS = 300, 5      # 5 falhas em 5 minutos bloqueiam o par (IP, e-mail)

FAILS = {}
FAILS_LOCK = threading.Lock()
DUMMY_HASH = db.hash_password("senha-inexistente")   # iguala o tempo de resposta de e-mails desconhecidos


class ApiError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status, self.message = status, message


# ───────── utilidades ─────────
def now_sql():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def load_env():
    """Lê KEY=VALUE de backend/.env ou ./.env (sem sobrescrever variáveis já definidas)."""
    for path in (db.BASE / ".env", ROOT / ".env"):
        if path.is_file():
            for line in path.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, value = line.split("=", 1)
                    os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def need_str(data, key, lo=1, hi=120):
    value = data.get(key)
    if not isinstance(value, str) or not (lo <= len(value.strip()) <= hi):
        raise ApiError(400, f"Campo '{key}' inválido.")
    return value.strip()


def need_int(data, key, lo, hi, default=None):
    value = data.get(key, default)
    if isinstance(value, bool) or not isinstance(value, int) or not (lo <= value <= hi):
        raise ApiError(400, f"Campo '{key}' inválido (inteiro de {lo} a {hi}).")
    return value


def need_float(data, key, lo, hi, default=0.0):
    value = data.get(key, default)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not (lo <= value <= hi):
        raise ApiError(400, f"Campo '{key}' inválido.")
    return float(value)


def parse_when(value):
    if value is None:
        return datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    if not isinstance(value, str):
        raise ApiError(400, "Campo 'iniciada_em' inválido.")
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise ApiError(400, "Campo 'iniciada_em' inválido.")
    if dt.tzinfo:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt.strftime("%Y-%m-%dT%H:%M:%S")


def exercise_id(conn, key):
    if not isinstance(key, str) or not re.fullmatch(r"[a-z_]{1,30}", key):
        raise ApiError(400, "Exercício inválido.")
    row = conn.execute("SELECT id FROM exercicios WHERE chave = ?", (key,)).fetchone()
    if not row:
        raise ApiError(400, "Exercício desconhecido.")
    return row["id"]


def valid_video_url(url):
    if len(url) > 500 or re.search(r"\s", url):
        return False
    parsed = urlparse(url)
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


# ───────── rotas da API ─────────
def r_health(h, q):
    h.send_json(200, {"status": "ok", "banco": "sqlite"})


def r_login(h, q):
    data = h.json_body()
    email = need_str(data, "email", 3, 160).lower()
    senha = data.get("senha")
    if not isinstance(senha, str) or not (1 <= len(senha) <= 200):
        raise ApiError(400, "Campo 'senha' inválido.")
    key, now = (h.client_address[0], email), time.time()
    with FAILS_LOCK:
        recent = [t for t in FAILS.get(key, []) if now - t < LOGIN_WINDOW]
        FAILS[key] = recent
        if len(recent) >= LOGIN_MAX_FAILS:
            raise ApiError(429, "Muitas tentativas. Aguarde alguns minutos.")
    with closing(db.connect(h.server.db_path)) as conn:
        user = conn.execute("SELECT * FROM usuarios WHERE email = ?", (email,)).fetchone()
        ok = db.verify_password(senha, user["senha_hash"] if user else DUMMY_HASH) and user is not None
        if not ok:
            with FAILS_LOCK:
                FAILS.setdefault(key, []).append(now)
            raise ApiError(401, "E-mail ou senha incorretos.")
        with FAILS_LOCK:
            FAILS.pop(key, None)
        token = secrets.token_urlsafe(32)
        expires = (datetime.now(timezone.utc) + timedelta(days=h.server.session_days)).strftime("%Y-%m-%d %H:%M:%S")
        with conn:
            conn.execute("DELETE FROM tokens WHERE expira_em < ?", (now_sql(),))
            conn.execute("INSERT INTO tokens (token_hash, usuario_id, expira_em) VALUES (?, ?, ?)",
                         (db.token_hash(token), user["id"], expires))
    h.send_json(200, {"token": token, "usuario": {"id": user["id"], "nome": user["nome"], "email": user["email"], "perfil": user["perfil"]}})


def r_logout(h, q):
    user, token = h.auth()
    with closing(db.connect(h.server.db_path)) as conn, conn:
        conn.execute("DELETE FROM tokens WHERE token_hash = ?", (db.token_hash(token),))
    h.send_empty(204)


def r_me(h, q):
    user, _ = h.auth()
    h.send_json(200, {"id": user["id"], "nome": user["nome"], "email": user["email"], "perfil": user["perfil"]})


def r_exercicios(h, q):
    with closing(db.connect(h.server.db_path)) as conn:
        rows = conn.execute("SELECT chave, nome, articulacao, plano, repouso_graus, faixa_min, faixa_max, direcao FROM exercicios ORDER BY id").fetchall()
    h.send_json(200, [dict(r) for r in rows])


def r_sessoes_list(h, q):
    user, _ = h.auth()
    with closing(db.connect(h.server.db_path)) as conn:
        rows = conn.execute(
            """SELECT s.id, s.tipo, s.iniciada_em, s.reps_validas, s.reps_incompletas, s.velocidade_angular, s.precisao_pct,
                      e.chave AS exercicio, e.nome AS exercicio_nome
                 FROM sessoes s LEFT JOIN exercicios e ON e.id = s.exercicio_id
                WHERE s.usuario_id = ? ORDER BY s.iniciada_em DESC, s.id DESC LIMIT 200""", (user["id"],)).fetchall()
        sessions = [dict(r, etapas=[]) for r in rows]
        if sessions:
            ids = [s["id"] for s in sessions]
            marks = ",".join("?" * len(ids))
            steps = conn.execute(
                f"""SELECT et.sessao_id, et.ordem, e.chave AS exercicio, e.nome AS exercicio_nome, et.meta_reps, et.reps_validas
                      FROM sessao_etapas et JOIN exercicios e ON e.id = et.exercicio_id
                     WHERE et.sessao_id IN ({marks}) ORDER BY et.sessao_id, et.ordem""", ids).fetchall()
            by_id = {s["id"]: s for s in sessions}
            for st in steps:
                by_id[st["sessao_id"]]["etapas"].append({k: st[k] for k in ("ordem", "exercicio", "exercicio_nome", "meta_reps", "reps_validas")})
    h.send_json(200, sessions)


def r_sessoes_create(h, q):
    user, _ = h.auth()
    data = h.json_body()
    tipo = data.get("tipo")
    if tipo not in ("exercicio", "circuito"):
        raise ApiError(400, "Campo 'tipo' inválido.")
    when = parse_when(data.get("iniciada_em"))
    valid = need_int(data, "reps_validas", 0, 100000, 0)
    incomplete = need_int(data, "reps_incompletas", 0, 100000, 0)
    speed = need_float(data, "velocidade_angular", 0, 100000)
    accuracy = need_int(data, "precisao_pct", 0, 100, 0)
    with closing(db.connect(h.server.db_path)) as conn, conn:
        ex_id = exercise_id(conn, data.get("exercicio")) if tipo == "exercicio" else None
        steps = []
        if tipo == "circuito":
            raw = data.get("etapas")
            if not isinstance(raw, list) or not (1 <= len(raw) <= 20):
                raise ApiError(400, "Um circuito precisa de 1 a 20 etapas.")
            for i, st in enumerate(raw, start=1):
                if not isinstance(st, dict):
                    raise ApiError(400, "Etapa inválida.")
                steps.append((i, exercise_id(conn, st.get("exercicio")), need_int(st, "meta_reps", 1, 999), need_int(st, "reps_validas", 0, 100000, 0)))
        cur = conn.execute(
            """INSERT INTO sessoes (usuario_id, tipo, exercicio_id, iniciada_em, reps_validas, reps_incompletas, velocidade_angular, precisao_pct)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""", (user["id"], tipo, ex_id, when, valid, incomplete, speed, accuracy))
        for order, eid, goal, done in steps:
            conn.execute("INSERT INTO sessao_etapas (sessao_id, ordem, exercicio_id, meta_reps, reps_validas) VALUES (?, ?, ?, ?, ?)",
                         (cur.lastrowid, order, eid, goal, done))
    h.send_json(201, {"id": cur.lastrowid})


def r_sessoes_delete_one(h, q, sid):
    user, _ = h.auth()
    with closing(db.connect(h.server.db_path)) as conn, conn:
        cur = conn.execute("DELETE FROM sessoes WHERE id = ? AND usuario_id = ?", (int(sid), user["id"]))
    if cur.rowcount == 0:
        raise ApiError(404, "Sessão não encontrada.")
    h.send_empty(204)


def r_sessoes_delete_all(h, q):
    user, _ = h.auth()
    with closing(db.connect(h.server.db_path)) as conn, conn:
        conn.execute("DELETE FROM sessoes WHERE usuario_id = ?", (user["id"],))
    h.send_empty(204)


def r_videos_list(h, q):
    key = (q.get("exercicio") or [None])[0]
    sql = """SELECT v.id, v.titulo, v.url, v.criado_em, e.chave AS exercicio, e.nome AS exercicio_nome, u.nome AS professor, v.professor_id
               FROM videos_professores v JOIN exercicios e ON e.id = v.exercicio_id JOIN usuarios u ON u.id = v.professor_id"""
    with closing(db.connect(h.server.db_path)) as conn:
        if key:
            rows = conn.execute(sql + " WHERE e.chave = ? ORDER BY v.criado_em DESC, v.id DESC", (key,)).fetchall()
        else:
            rows = conn.execute(sql + " ORDER BY v.criado_em DESC, v.id DESC").fetchall()
    h.send_json(200, [dict(r) for r in rows])


def r_videos_create(h, q):
    user, _ = h.auth()
    if user["perfil"] != "professor":
        raise ApiError(403, "Somente professores podem publicar vídeos.")
    data = h.json_body()
    title = need_str(data, "titulo", 1, 120)
    url = need_str(data, "url", 8, 500)
    if not valid_video_url(url):
        raise ApiError(400, "Informe um link http(s) válido.")
    with closing(db.connect(h.server.db_path)) as conn, conn:
        cur = conn.execute("INSERT INTO videos_professores (exercicio_id, professor_id, titulo, url) VALUES (?, ?, ?, ?)",
                           (exercise_id(conn, data.get("exercicio")), user["id"], title, url))
    h.send_json(201, {"id": cur.lastrowid})


def r_videos_delete(h, q, vid):
    user, _ = h.auth()
    if user["perfil"] != "professor":
        raise ApiError(403, "Somente professores podem remover vídeos.")
    with closing(db.connect(h.server.db_path)) as conn, conn:
        cur = conn.execute("DELETE FROM videos_professores WHERE id = ? AND professor_id = ?", (int(vid), user["id"]))
    if cur.rowcount == 0:
        raise ApiError(404, "Vídeo não encontrado (ou não é seu).")
    h.send_empty(204)


ROUTES = [
    ("GET", r"/api/health", r_health),
    ("POST", r"/api/login", r_login),
    ("POST", r"/api/logout", r_logout),
    ("GET", r"/api/me", r_me),
    ("GET", r"/api/exercicios", r_exercicios),
    ("GET", r"/api/sessoes", r_sessoes_list),
    ("POST", r"/api/sessoes", r_sessoes_create),
    ("DELETE", r"/api/sessoes", r_sessoes_delete_all),
    ("DELETE", r"/api/sessoes/(\d{1,12})", r_sessoes_delete_one),
    ("GET", r"/api/videos", r_videos_list),
    ("POST", r"/api/videos", r_videos_create),
    ("DELETE", r"/api/videos/(\d{1,12})", r_videos_delete),
]
ROUTES = [(m, re.compile(p), fn) for m, p, fn in ROUTES]


# ───────── servidor HTTP ─────────
class Handler(BaseHTTPRequestHandler):
    server_version = "FormaCertaAI/1.0"

    # --- respostas ---
    def _start(self, status, ctype, length, extra=None):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(length))
        self.send_header("X-Content-Type-Options", "nosniff")
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()

    def send_json(self, status, data):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self._start(status, "application/json; charset=utf-8", len(body), {"Cache-Control": "no-store"})
        self.wfile.write(body)

    def send_empty(self, status):
        self._start(status, "text/plain; charset=utf-8", 0, {"Cache-Control": "no-store"})

    def error(self, status, message):
        self.send_json(status, {"erro": message})

    # --- entrada ---
    def json_body(self):
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            raise ApiError(400, "Content-Length inválido.")
        if length <= 0 or length > MAX_BODY:
            raise ApiError(400 if length <= 0 else 413, "Corpo da requisição ausente ou grande demais.")
        try:
            data = json.loads(self.rfile.read(length).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            raise ApiError(400, "JSON inválido.")
        if not isinstance(data, dict):
            raise ApiError(400, "O corpo deve ser um objeto JSON.")
        return data

    def auth(self):
        match = re.fullmatch(r"Bearer ([A-Za-z0-9_\-]{20,100})", self.headers.get("Authorization", ""))
        if not match:
            raise ApiError(401, "Faça login para continuar.")
        token = match.group(1)
        with closing(db.connect(self.server.db_path)) as conn:
            row = conn.execute(
                """SELECT u.* FROM tokens t JOIN usuarios u ON u.id = t.usuario_id
                    WHERE t.token_hash = ? AND t.expira_em > ?""", (db.token_hash(token), now_sql())).fetchone()
        if not row:
            raise ApiError(401, "Sessão expirada. Faça login novamente.")
        return row, token

    # --- despacho ---
    def do_GET(self): self._route("GET")
    def do_POST(self): self._route("POST")
    def do_DELETE(self): self._route("DELETE")
    def do_HEAD(self): self._route("HEAD")
    def do_PUT(self): self._route("PUT")

    def _route(self, method):
        parsed = urlparse(self.path)
        if parsed.path.startswith("/api/") or parsed.path == "/api":
            return self._api(method, parsed.path, parse_qs(parsed.query))
        if method in ("GET", "HEAD"):
            return self._static(parsed.path, method == "HEAD")
        self.send_error(405)

    def _api(self, method, path, query):
        try:
            allowed = False
            for m, pattern, fn in ROUTES:
                match = pattern.fullmatch(path)
                if match:
                    allowed = True
                    if m == method:
                        return fn(self, query, *match.groups())
            raise ApiError(405 if allowed else 404, "Método não permitido." if allowed else "Rota não encontrada.")
        except ApiError as exc:
            self.error(exc.status, exc.message)
        except Exception:
            traceback.print_exc()
            self.error(500, "Erro interno do servidor.")

    def _static(self, raw_path, head_only):
        path = unquote(raw_path)
        if path in ("", "/"):
            path = "/index.html"
        parts = [p for p in path.split("/") if p]
        bad = (not parts or any(p.startswith(".") or "\\" in p or ":" in p or "\x00" in p for p in parts))
        if bad or (len(parts) == 1 and parts[0] not in STATIC_FILES) or (len(parts) > 1 and parts[0] not in STATIC_DIRS):
            return self.error(404, "Não encontrado.")
        target = ROOT.joinpath(*parts).resolve()
        ctype = MIME.get(target.suffix.lower())
        if ROOT not in target.parents or not target.is_file() or ctype is None:
            return self.error(404, "Não encontrado.")
        size = target.stat().st_size
        start, end, status, extra = 0, size - 1, 200, {"Cache-Control": "no-cache", "Accept-Ranges": "bytes"}
        range_header = self.headers.get("Range")
        if range_header:
            m = re.fullmatch(r"bytes=(\d*)-(\d*)", range_header.strip())
            if not m or (m.group(1) == "" and m.group(2) == ""):
                return self._start(416, "text/plain; charset=utf-8", 0, {"Content-Range": f"bytes */{size}"})
            if m.group(1) == "":
                start, end = max(0, size - int(m.group(2))), size - 1
            else:
                start = int(m.group(1))
                end = min(int(m.group(2)), size - 1) if m.group(2) else size - 1
            if start > end or start >= size:
                return self._start(416, "text/plain; charset=utf-8", 0, {"Content-Range": f"bytes */{size}"})
            status = 206
            extra["Content-Range"] = f"bytes {start}-{end}/{size}"
        length = end - start + 1
        self._start(status, ctype, length, extra)
        if head_only:
            return
        with open(target, "rb") as fh:
            fh.seek(start)
            remaining = length
            while remaining > 0:
                chunk = fh.read(min(65536, remaining))
                if not chunk:
                    break
                self.wfile.write(chunk)
                remaining -= len(chunk)


def make_server(host, port, db_path, session_days=7):
    db.ensure_db(db_path)
    server = ThreadingHTTPServer((host, port), Handler)
    server.daemon_threads = True
    server.db_path = str(db_path)
    server.session_days = session_days
    return server


def main():
    load_env()
    parser = argparse.ArgumentParser(description="Servidor do FormaCerta AI (frontend + API + SQLite).")
    parser.add_argument("--host", default=os.environ.get("HOST", "127.0.0.1"), help="use 0.0.0.0 para acessar de outros dispositivos")
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8000")))
    parser.add_argument("--db", default=os.environ.get("DB_PATH", str(db.BASE / "formacerta.db")))
    parser.add_argument("--reset-db", action="store_true", help="apaga e recria o banco com os dados de teste")
    args = parser.parse_args()

    db_path = Path(args.db)
    if not db_path.is_absolute():
        db_path = ROOT / db_path
    if args.reset_db:
        db.reset_db(db_path)
        print("Banco recriado com os dados de teste.")
    server = make_server(args.host, args.port, db_path, int(os.environ.get("SESSION_DAYS", "7")))
    print(f"FormaCerta AI em http://{'localhost' if args.host in ('127.0.0.1', '0.0.0.0') else args.host}:{args.port}  (banco: {db_path})")
    print("Ctrl+C para encerrar.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nEncerrado.")
    finally:
        server.server_close()


if __name__ == "__main__":
    sys.exit(main())
