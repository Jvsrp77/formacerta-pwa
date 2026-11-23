-- Backup do banco FormaCerta AI (SQLite). Restaurar: python backend/db_tool.py restore <arquivo>
BEGIN TRANSACTION;
CREATE TABLE exercicios (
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
INSERT INTO "exercicios" VALUES(1,'squat','Agachamento','Joelho','Plano Sagital (Perfil)',155,70,100,'diminui');
INSERT INTO "exercicios" VALUES(2,'pushup','Flexão de Braço','Cotovelo','Plano Sagital (Perfil)',155,70,95,'diminui');
INSERT INTO "exercicios" VALUES(3,'bicep','Rosca Direta','Cotovelo','Plano Sagital / Frontal',150,40,65,'diminui');
INSERT INTO "exercicios" VALUES(4,'lateral_raise','Elevação Lateral','Ombro','Plano Frontal',25,80,95,'aumenta');
INSERT INTO "exercicios" VALUES(5,'lunge','Afundo (Lunge)','Joelho','Plano Sagital',155,75,100,'diminui');
CREATE TABLE sessao_etapas (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    sessao_id     INTEGER NOT NULL REFERENCES sessoes(id) ON DELETE CASCADE,
    ordem         INTEGER NOT NULL CHECK (ordem >= 1),
    exercicio_id  INTEGER NOT NULL REFERENCES exercicios(id),
    meta_reps     INTEGER NOT NULL CHECK (meta_reps >= 1),
    reps_validas  INTEGER NOT NULL DEFAULT 0 CHECK (reps_validas >= 0),
    UNIQUE (sessao_id, ordem)
);
INSERT INTO "sessao_etapas" VALUES(1,6,1,1,10,10);
INSERT INTO "sessao_etapas" VALUES(2,6,2,2,8,8);
INSERT INTO "sessao_etapas" VALUES(3,6,3,3,10,10);
CREATE TABLE sessoes (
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
INSERT INTO "sessoes" VALUES(1,1,'exercicio',1,'2026-11-16T19:10:00',12,3,138.0,80);
INSERT INTO "sessoes" VALUES(2,1,'exercicio',2,'2026-11-17T19:05:00',8,4,112.0,67);
INSERT INTO "sessoes" VALUES(3,1,'exercicio',3,'2026-11-18T18:50:00',10,2,96.0,83);
INSERT INTO "sessoes" VALUES(4,1,'exercicio',4,'2026-11-19T19:20:00',9,1,74.0,90);
INSERT INTO "sessoes" VALUES(5,1,'exercicio',5,'2026-11-20T19:15:00',10,5,101.0,67);
INSERT INTO "sessoes" VALUES(6,1,'circuito',NULL,'2026-11-21T19:30:00',28,4,118.0,88);
CREATE TABLE tokens (
    token_hash  TEXT    PRIMARY KEY,
    usuario_id  INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    expira_em   TEXT    NOT NULL
);
CREATE TABLE usuarios (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    nome        TEXT    NOT NULL CHECK (length(nome) BETWEEN 1 AND 120),
    email       TEXT    NOT NULL UNIQUE CHECK (length(email) BETWEEN 3 AND 160),
    senha_hash  TEXT    NOT NULL,                       -- pbkdf2_sha256$iteracoes$sal$hash
    perfil      TEXT    NOT NULL CHECK (perfil IN ('aluno', 'professor')),
    criado_em   TEXT    NOT NULL DEFAULT (datetime('now'))
);
INSERT INTO "usuarios" VALUES(1,'Aluno de Teste','aluno@teste.com','pbkdf2_sha256$600000$a1b2c3d4e5f60718293a4b5c6d7e8f90$d9a0afd6ae32d88641281bef10414cd1065030b5e5331ed42c165542c2fb72e9','aluno','2026-11-15 18:00:00');
INSERT INTO "usuarios" VALUES(2,'Professor de Teste','professor@teste.com','pbkdf2_sha256$600000$0f1e2d3c4b5a69788796a5b4c3d2e1f0$727691fb7f976ba343cb75f89d8ba80a7c1e197dca4c87618531b727658ea872','professor','2026-11-15 18:00:00');
CREATE TABLE videos_professores (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    exercicio_id  INTEGER NOT NULL REFERENCES exercicios(id),
    professor_id  INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    titulo        TEXT    NOT NULL CHECK (length(titulo) BETWEEN 1 AND 120),
    url           TEXT    NOT NULL CHECK (url LIKE 'http://%' OR url LIKE 'https://%' OR url LIKE '/videos/%'),
    criado_em     TEXT    NOT NULL DEFAULT (datetime('now'))
);
INSERT INTO "videos_professores" VALUES(1,1,2,'Agachamento: demonstração (FitnessScape, Wikimedia Commons, CC BY 3.0)','https://upload.wikimedia.org/wikipedia/commons/5/5c/Squat_-_exercise_demonstration_video.webm','2026-11-21 20:00:00');
INSERT INTO "videos_professores" VALUES(2,2,2,'Flexão de braço: séries intervaladas (Taco fleur, Wikimedia Commons, CC BY-SA 4.0)','https://upload.wikimedia.org/wikipedia/commons/9/98/Interval_Push-ups.webm','2026-11-21 20:01:00');
INSERT INTO "videos_professores" VALUES(3,3,2,'Rosca direta: barra EZ e barra reta (Colossus Fitness, Wikimedia Commons, CC BY 3.0)','https://upload.wikimedia.org/wikipedia/commons/e/ec/Video_of_EZ_Bar_Curl_and_Straight_Bar_Curl.webm','2026-11-21 20:02:00');
INSERT INTO "videos_professores" VALUES(4,5,2,'Afundo: passada à frente (Skhulile Mthiyane, Wikimedia Commons, CC BY-SA 4.0)','https://upload.wikimedia.org/wikipedia/commons/0/02/Forward_lunge_training.webm','2026-11-21 20:03:00');
CREATE INDEX idx_sessoes_usuario   ON sessoes (usuario_id, iniciada_em DESC);
CREATE INDEX idx_etapas_sessao     ON sessao_etapas (sessao_id);
CREATE INDEX idx_videos_exercicio  ON videos_professores (exercicio_id);
CREATE INDEX idx_tokens_usuario    ON tokens (usuario_id);
DELETE FROM "sqlite_sequence";
INSERT INTO "sqlite_sequence" VALUES('exercicios',5);
INSERT INTO "sqlite_sequence" VALUES('usuarios',2);
INSERT INTO "sqlite_sequence" VALUES('sessoes',6);
INSERT INTO "sqlite_sequence" VALUES('sessao_etapas',3);
INSERT INTO "sqlite_sequence" VALUES('videos_professores',4);
COMMIT;
