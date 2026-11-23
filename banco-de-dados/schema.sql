-- ============================================================
-- FormaCerta AI — esquema do banco de dados (SQLite 3)
-- Cria todas as tabelas, restrições e índices.
-- Uso: python backend/db_tool.py reset   (ou ver instrucoes-banco.md)
-- ============================================================
PRAGMA foreign_keys = ON;

-- Pessoas que usam o sistema: alunos (praticantes) e professores.
CREATE TABLE IF NOT EXISTS usuarios (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    nome        TEXT    NOT NULL CHECK (length(nome) BETWEEN 1 AND 120),
    email       TEXT    NOT NULL UNIQUE CHECK (length(email) BETWEEN 3 AND 160),
    senha_hash  TEXT    NOT NULL,                       -- pbkdf2_sha256$iteracoes$sal$hash
    perfil      TEXT    NOT NULL CHECK (perfil IN ('aluno', 'professor')),
    criado_em   TEXT    NOT NULL DEFAULT (datetime('now'))
);

-- Catálogo dos exercícios analisados (espelha js/config/exercises.js).
CREATE TABLE IF NOT EXISTS exercicios (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    chave          TEXT    NOT NULL UNIQUE,             -- squat, pushup, bicep, lateral_raise, lunge
    nome           TEXT    NOT NULL,
    articulacao    TEXT    NOT NULL,                    -- ângulo principal medido
    plano          TEXT    NOT NULL,                    -- plano anatômico de filmagem
    repouso_graus  INTEGER NOT NULL,                    -- limiar de repouso
    faixa_min      INTEGER NOT NULL,                    -- faixa válida: mínimo (graus)
    faixa_max      INTEGER NOT NULL,                    -- faixa válida: máximo (graus)
    direcao        TEXT    NOT NULL CHECK (direcao IN ('diminui', 'aumenta')),
    CHECK (faixa_min < faixa_max)
);

-- Uma sessão de treino de um usuário (exercício único ou circuito).
CREATE TABLE IF NOT EXISTS sessoes (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    usuario_id          INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    tipo                TEXT    NOT NULL CHECK (tipo IN ('exercicio', 'circuito')),
    exercicio_id        INTEGER REFERENCES exercicios(id),   -- NULL quando tipo = 'circuito'
    iniciada_em         TEXT    NOT NULL,
    reps_validas        INTEGER NOT NULL DEFAULT 0 CHECK (reps_validas >= 0),
    reps_incompletas    INTEGER NOT NULL DEFAULT 0 CHECK (reps_incompletas >= 0),
    velocidade_angular  REAL    NOT NULL DEFAULT 0 CHECK (velocidade_angular >= 0),   -- graus/s
    precisao_pct        INTEGER NOT NULL DEFAULT 0 CHECK (precisao_pct BETWEEN 0 AND 100),
    CHECK ((tipo = 'exercicio' AND exercicio_id IS NOT NULL) OR (tipo = 'circuito' AND exercicio_id IS NULL))
);

-- Etapas (exercícios) de uma sessão do tipo circuito.
CREATE TABLE IF NOT EXISTS sessao_etapas (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    sessao_id     INTEGER NOT NULL REFERENCES sessoes(id) ON DELETE CASCADE,
    ordem         INTEGER NOT NULL CHECK (ordem >= 1),
    exercicio_id  INTEGER NOT NULL REFERENCES exercicios(id),
    meta_reps     INTEGER NOT NULL CHECK (meta_reps >= 1),
    reps_validas  INTEGER NOT NULL DEFAULT 0 CHECK (reps_validas >= 0),
    UNIQUE (sessao_id, ordem)
);

-- Biblioteca de vídeos de referência publicados por professores.
CREATE TABLE IF NOT EXISTS videos_professores (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    exercicio_id  INTEGER NOT NULL REFERENCES exercicios(id),
    professor_id  INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    titulo        TEXT    NOT NULL CHECK (length(titulo) BETWEEN 1 AND 120),
    url           TEXT    NOT NULL CHECK (url LIKE 'http://%' OR url LIKE 'https://%' OR url LIKE '/videos/%'),
    criado_em     TEXT    NOT NULL DEFAULT (datetime('now'))
);

-- Tokens de login (guarda apenas o SHA-256 do token entregue ao navegador).
CREATE TABLE IF NOT EXISTS tokens (
    token_hash  TEXT    PRIMARY KEY,
    usuario_id  INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    expira_em   TEXT    NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_sessoes_usuario   ON sessoes (usuario_id, iniciada_em DESC);
CREATE INDEX IF NOT EXISTS idx_etapas_sessao     ON sessao_etapas (sessao_id);
CREATE INDEX IF NOT EXISTS idx_videos_exercicio  ON videos_professores (exercicio_id);
CREATE INDEX IF NOT EXISTS idx_tokens_usuario    ON tokens (usuario_id);
