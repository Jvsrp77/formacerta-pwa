"""Testes automatizados da API e do servidor estático (unittest, sem dependências).

Executar a partir da raiz do projeto:
    python -m unittest discover -s backend/tests -v
"""
import http.client
import json
import sqlite3
import sys
import tempfile
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import app  # noqa: E402
import db  # noqa: E402

ALUNO = ("aluno@teste.com", "aluno123")
PROFESSOR = ("professor@teste.com", "prof123")


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.db_path = Path(cls.tmp.name) / "teste.db"
        cls.server = app.make_server("127.0.0.1", 0, cls.db_path)
        cls.port = cls.server.server_address[1]
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.tmp.cleanup()

    def setUp(self):
        app.FAILS.clear()

    # ---- helpers ----
    def call(self, method, path, body=None, token=None, headers=None, raw=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        hdrs = dict(headers or {})
        if token:
            hdrs["Authorization"] = f"Bearer {token}"
        payload = raw
        if body is not None:
            payload = json.dumps(body).encode("utf-8")
            hdrs["Content-Type"] = "application/json"
        conn.request(method, path, body=payload, headers=hdrs)
        resp = conn.getresponse()
        data = resp.read()
        ctype = resp.getheader("Content-Type", "")
        parsed = json.loads(data) if data and "json" in ctype else data
        out = (resp.status, parsed, dict(resp.getheaders()))
        conn.close()
        return out

    def login(self, creds):
        status, data, _ = self.call("POST", "/api/login", {"email": creds[0], "senha": creds[1]})
        self.assertEqual(status, 200, data)
        return data["token"]

    def sql(self, query, params=()):
        conn = db.connect(self.db_path)
        try:
            with conn:
                return conn.execute(query, params).fetchall()
        finally:
            conn.close()

    def new_user(self, email, perfil):
        self.sql("INSERT OR IGNORE INTO usuarios (nome, email, senha_hash, perfil) VALUES (?, ?, ?, ?)",
                 (f"Teste {perfil}", email, db.hash_password("x1y2z3"), perfil))
        return (email, "x1y2z3")

    # ---- saúde e catálogo ----
    def test_health(self):
        status, data, _ = self.call("GET", "/api/health")
        self.assertEqual((status, data["status"]), (200, "ok"))

    def test_exercicios_catalogo(self):
        status, data, _ = self.call("GET", "/api/exercicios")
        self.assertEqual(status, 200)
        self.assertEqual({e["chave"] for e in data}, {"squat", "pushup", "bicep", "lateral_raise", "lunge"})

    # ---- autenticação ----
    def test_login_ok_e_me(self):
        token = self.login(ALUNO)
        status, me, _ = self.call("GET", "/api/me", token=token)
        self.assertEqual((status, me["perfil"], me["email"]), (200, "aluno", ALUNO[0]))

    def test_login_senha_errada(self):
        status, data, _ = self.call("POST", "/api/login", {"email": ALUNO[0], "senha": "errada"})
        self.assertEqual(status, 401)
        self.assertNotIn("token", data)

    def test_login_email_inexistente(self):
        status, _, _ = self.call("POST", "/api/login", {"email": "ninguem@teste.com", "senha": "qualquer"})
        self.assertEqual(status, 401)

    def test_login_injecao_sql(self):
        for email in ("' OR '1'='1", "aluno@teste.com' --", "x'; DROP TABLE usuarios; --"):
            status, data, _ = self.call("POST", "/api/login", {"email": email, "senha": "' OR '1'='1"})
            self.assertEqual(status, 401, email)
        self.assertGreaterEqual(self.sql("SELECT count(*) FROM usuarios")[0][0], 2)

    def test_login_limite_de_tentativas(self):
        for _ in range(app.LOGIN_MAX_FAILS):
            self.assertEqual(self.call("POST", "/api/login", {"email": ALUNO[0], "senha": "errada"})[0], 401)
        self.assertEqual(self.call("POST", "/api/login", {"email": ALUNO[0], "senha": ALUNO[1]})[0], 429)

    def test_login_corpo_invalido(self):
        self.assertEqual(self.call("POST", "/api/login", raw=b"isso nao e json")[0], 400)
        self.assertEqual(self.call("POST", "/api/login", {"email": 123, "senha": "x"})[0], 400)

    def test_rotas_exigem_login(self):
        self.assertEqual(self.call("GET", "/api/sessoes")[0], 401)
        self.assertEqual(self.call("GET", "/api/sessoes", token="token-invalido-token-invalido-1234")[0], 401)
        self.assertEqual(self.call("POST", "/api/sessoes", {"tipo": "exercicio"})[0], 401)

    def test_token_expirado(self):
        token = self.login(ALUNO)
        self.sql("UPDATE tokens SET expira_em = '2000-01-01 00:00:00' WHERE token_hash = ?", (db.token_hash(token),))
        self.assertEqual(self.call("GET", "/api/me", token=token)[0], 401)

    def test_logout_invalida_token(self):
        token = self.login(ALUNO)
        self.assertEqual(self.call("POST", "/api/logout", token=token)[0], 204)
        self.assertEqual(self.call("GET", "/api/me", token=token)[0], 401)

    def test_token_nao_fica_em_texto_puro_no_banco(self):
        token = self.login(ALUNO)
        self.assertEqual(self.sql("SELECT 1 FROM tokens WHERE token_hash = ?", (token,)), [])
        self.assertEqual(len(self.sql("SELECT 1 FROM tokens WHERE token_hash = ?", (db.token_hash(token),))), 1)

    # ---- sessões ----
    def test_lista_sessoes_do_seed(self):
        token = self.login(ALUNO)
        status, sessions, _ = self.call("GET", "/api/sessoes", token=token)
        self.assertEqual(status, 200)
        seeded = [s for s in sessions if s["id"] <= 6]
        self.assertEqual(len(seeded), 6)
        circuito = next(s for s in sessions if s["id"] == 6)
        self.assertEqual(circuito["tipo"], "circuito")
        self.assertEqual([e["exercicio"] for e in circuito["etapas"]], ["squat", "pushup", "bicep"])
        self.assertEqual(sessions[0]["iniciada_em"] >= sessions[-1]["iniciada_em"], True)

    def test_cria_e_apaga_sessao_exercicio(self):
        token = self.login(ALUNO)
        body = {"tipo": "exercicio", "exercicio": "lunge", "iniciada_em": "2026-11-22T10:00:00Z",
                "reps_validas": 7, "reps_incompletas": 2, "velocidade_angular": 88.5, "precisao_pct": 78}
        status, created, _ = self.call("POST", "/api/sessoes", body, token=token)
        self.assertEqual(status, 201)
        sid = created["id"]
        _, sessions, _ = self.call("GET", "/api/sessoes", token=token)
        mine = next(s for s in sessions if s["id"] == sid)
        self.assertEqual((mine["exercicio"], mine["reps_validas"], mine["precisao_pct"]), ("lunge", 7, 78))
        self.assertEqual(self.call("DELETE", f"/api/sessoes/{sid}", token=token)[0], 204)
        self.assertEqual(self.call("DELETE", f"/api/sessoes/{sid}", token=token)[0], 404)

    def test_cria_sessao_circuito(self):
        token = self.login(ALUNO)
        body = {"tipo": "circuito", "reps_validas": 18, "reps_incompletas": 2, "precisao_pct": 90,
                "etapas": [{"exercicio": "squat", "meta_reps": 10, "reps_validas": 10},
                           {"exercicio": "lunge", "meta_reps": 8, "reps_validas": 8}]}
        status, created, _ = self.call("POST", "/api/sessoes", body, token=token)
        self.assertEqual(status, 201)
        _, sessions, _ = self.call("GET", "/api/sessoes", token=token)
        mine = next(s for s in sessions if s["id"] == created["id"])
        self.assertEqual([(e["ordem"], e["exercicio"]) for e in mine["etapas"]], [(1, "squat"), (2, "lunge")])

    def test_validacao_de_sessao(self):
        token = self.login(ALUNO)
        ok = {"tipo": "exercicio", "exercicio": "squat", "reps_validas": 1, "reps_incompletas": 0, "precisao_pct": 100}
        invalid = [
            dict(ok, tipo="outro"),
            dict(ok, exercicio="nao_existe"),
            dict(ok, exercicio="squat'; DROP TABLE sessoes;--"),
            dict(ok, reps_validas=-1),
            dict(ok, reps_validas=True),
            dict(ok, precisao_pct=150),
            dict(ok, velocidade_angular="rapido"),
            dict(ok, iniciada_em="ontem"),
            {"tipo": "circuito", "etapas": []},
            {"tipo": "circuito", "etapas": [{"exercicio": "squat", "meta_reps": 0}]},
        ]
        for body in invalid:
            self.assertEqual(self.call("POST", "/api/sessoes", body, token=token)[0], 400, body)
        self.assertEqual(self.sql("SELECT count(*) FROM sessoes WHERE iniciada_em = 'ontem'")[0][0], 0)

    def test_corpo_grande_demais(self):
        token = self.login(ALUNO)
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.putrequest("POST", "/api/sessoes")
        conn.putheader("Authorization", f"Bearer {token}")
        conn.putheader("Content-Length", str(app.MAX_BODY + 1))
        conn.endheaders()
        self.assertEqual(conn.getresponse().status, 413)
        conn.close()

    def test_sessoes_isoladas_entre_usuarios(self):
        outro = self.new_user("outro.aluno@teste.com", "aluno")
        t_outro, t_aluno = self.login(outro), self.login(ALUNO)
        _, mine, _ = self.call("GET", "/api/sessoes", token=t_outro)
        self.assertEqual(mine, [])
        _, alunos, _ = self.call("GET", "/api/sessoes", token=t_aluno)
        self.assertEqual(self.call("DELETE", f"/api/sessoes/{alunos[0]['id']}", token=t_outro)[0], 404)

    def test_apagar_todas_as_sessoes(self):
        outro = self.new_user("apagar.tudo@teste.com", "aluno")
        token = self.login(outro)
        body = {"tipo": "exercicio", "exercicio": "bicep", "reps_validas": 3}
        self.call("POST", "/api/sessoes", body, token=token)
        self.assertEqual(self.call("DELETE", "/api/sessoes", token=token)[0], 204)
        self.assertEqual(self.call("GET", "/api/sessoes", token=token)[1], [])

    # ---- vídeos de professores ----
    def test_videos_fluxo_do_professor(self):
        prof = self.login(PROFESSOR)
        video = {"exercicio": "squat", "titulo": "Agachamento: execução correta", "url": "https://exemplo.com/video.mp4"}
        status, created, _ = self.call("POST", "/api/videos", video, token=prof)
        self.assertEqual(status, 201)
        _, lista, _ = self.call("GET", "/api/videos?exercicio=squat")
        item = next(v for v in lista if v["id"] == created["id"])
        self.assertEqual((item["professor"], item["exercicio"]), ("Professor de Teste", "squat"))
        _, outros, _ = self.call("GET", "/api/videos?exercicio=lunge")
        self.assertEqual([v for v in outros if v["id"] == created["id"]], [])
        self.assertEqual(self.call("DELETE", f"/api/videos/{created['id']}", token=prof)[0], 204)

    def test_aluno_nao_publica_video(self):
        aluno = self.login(ALUNO)
        video = {"exercicio": "squat", "titulo": "x", "url": "https://exemplo.com/v"}
        self.assertEqual(self.call("POST", "/api/videos", video, token=aluno)[0], 403)
        self.assertEqual(self.call("POST", "/api/videos", video)[0], 401)

    def test_video_rejeita_urls_perigosas(self):
        prof = self.login(PROFESSOR)
        for url in ("javascript:alert(1)", "ftp://exemplo.com/v", "data:text/html,<script>1</script>", "https://", "https://a b.com", "nao-e-url"):
            body = {"exercicio": "squat", "titulo": "t", "url": url}
            self.assertEqual(self.call("POST", "/api/videos", body, token=prof)[0], 400, url)

    def test_professor_so_apaga_o_proprio_video(self):
        outro = self.new_user("outro.prof@teste.com", "professor")
        t1, t2 = self.login(PROFESSOR), self.login(outro)
        _, created, _ = self.call("POST", "/api/videos", {"exercicio": "pushup", "titulo": "t", "url": "https://exemplo.com/p"}, token=t1)
        self.assertEqual(self.call("DELETE", f"/api/videos/{created['id']}", token=t2)[0], 404)
        self.assertEqual(self.call("DELETE", f"/api/videos/{created['id']}", token=t1)[0], 204)

    # ---- métodos e rotas ----
    def test_metodo_nao_permitido_e_rota_inexistente(self):
        self.assertEqual(self.call("PUT", "/api/sessoes")[0], 405)
        self.assertEqual(self.call("GET", "/api/nao-existe")[0], 404)

    # ---- arquivos estáticos ----
    def test_estaticos_publicos(self):
        status, body, headers = self.call("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn(b"FormaCerta", body)
        self.assertIn("text/html", headers["Content-Type"])
        status, _, headers = self.call("GET", "/js/main.js")
        self.assertEqual(status, 200)
        self.assertIn("javascript", headers["Content-Type"])
        self.assertEqual(self.call("GET", "/css/01-tokens.css")[0], 200)
        self.assertEqual(self.call("GET", "/manifest.json")[0], 200)

    def test_arquivos_privados_nao_sao_publicados(self):
        for path in ("/backend/app.py", "/backend/db.py", "/backend/formacerta.db", "/banco-de-dados/schema.sql",
                     "/banco-de-dados/seed.sql", "/.git/config", "/.env", "/README.md", "/../backend/app.py",
                     "/%2e%2e/backend/app.py", "/js/../backend/app.py", "/js/%2e%2e/backend/app.py", "/js/..%5cbackend%5capp.py"):
            self.assertEqual(self.call("GET", path)[0], 404, path)

    def test_range_de_arquivo(self):
        status, body, headers = self.call("GET", "/js/main.js", headers={"Range": "bytes=0-9"})
        self.assertEqual((status, len(body)), (206, 10))
        self.assertTrue(headers["Content-Range"].startswith("bytes 0-9/"))
        self.assertEqual(self.call("GET", "/js/main.js", headers={"Range": "bytes=99999999-"})[0], 416)
        self.assertEqual(self.call("GET", "/js/main.js", headers={"Range": "lixo"})[0], 416)

    def test_cabecalhos_de_seguranca(self):
        for path in ("/", "/api/health"):
            self.assertEqual(self.call("GET", path)[2].get("X-Content-Type-Options"), "nosniff", path)


class DbTests(unittest.TestCase):
    def test_dump_e_restauracao_preservam_os_dados(self):
        with tempfile.TemporaryDirectory() as tmp:
            original, copia, backup = Path(tmp) / "a.db", Path(tmp) / "b.db", Path(tmp) / "backup.sql"
            db.init_db(original)
            db.dump(original, backup)
            db.restore(copia, backup)
            tables = ("usuarios", "exercicios", "sessoes", "sessao_etapas", "videos_professores")
            counts = {}
            for name, path in (("original", original), ("copia", copia)):
                conn = db.connect(path)
                try:
                    counts[name] = {t: conn.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in tables}
                    self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])
                finally:
                    conn.close()
            self.assertEqual(counts["original"], counts["copia"])
            self.assertEqual(counts["original"]["sessoes"], 6)

    def test_senha_pbkdf2(self):
        stored = db.hash_password("segredo")
        self.assertTrue(db.verify_password("segredo", stored))
        self.assertFalse(db.verify_password("outra", stored))
        self.assertFalse(db.verify_password("segredo", "formato-invalido"))
        self.assertNotIn("segredo", stored)


if __name__ == "__main__":
    unittest.main()
