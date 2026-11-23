-- ============================================================
-- FormaCerta AI — dados iniciais e de TESTE (SQLite 3)
-- Os usuários, sessões e vídeos abaixo são FICTÍCIOS, só para demonstração.
-- Contas de teste (senhas em README.md / instrucoes-banco.md):
--   aluno@teste.com (perfil aluno)  ·  professor@teste.com (perfil professor)
-- ============================================================
PRAGMA foreign_keys = ON;

-- Catálogo dos 5 exercícios (mesmos valores de js/config/exercises.js)
INSERT INTO exercicios (id, chave, nome, articulacao, plano, repouso_graus, faixa_min, faixa_max, direcao) VALUES
    (1, 'squat',         'Agachamento',      'Joelho',  'Plano Sagital (Perfil)',  155,  70, 100, 'diminui'),
    (2, 'pushup',        'Flexão de Braço',  'Cotovelo', 'Plano Sagital (Perfil)', 155,  70,  95, 'diminui'),
    (3, 'bicep',         'Rosca Direta',     'Cotovelo', 'Plano Sagital / Frontal', 150, 40,  65, 'diminui'),
    (4, 'lateral_raise', 'Elevação Lateral', 'Ombro',   'Plano Frontal',            25,  80,  95, 'aumenta'),
    (5, 'lunge',         'Afundo (Lunge)',   'Joelho',  'Plano Sagital',           155,  75, 100, 'diminui');

-- Usuários de teste (senha armazenada como hash PBKDF2-SHA256, nunca em texto puro)
INSERT INTO usuarios (id, nome, email, senha_hash, perfil, criado_em) VALUES
    (1, 'Aluno de Teste',     'aluno@teste.com',     'pbkdf2_sha256$600000$a1b2c3d4e5f60718293a4b5c6d7e8f90$d9a0afd6ae32d88641281bef10414cd1065030b5e5331ed42c165542c2fb72e9', 'aluno',     '2026-11-15 18:00:00'),
    (2, 'Professor de Teste', 'professor@teste.com', 'pbkdf2_sha256$600000$0f1e2d3c4b5a69788796a5b4c3d2e1f0$727691fb7f976ba343cb75f89d8ba80a7c1e197dca4c87618531b727658ea872', 'professor', '2026-11-15 18:00:00');

-- Sessões de treino fictícias do aluno de teste (5 exercícios únicos + 1 circuito)
INSERT INTO sessoes (id, usuario_id, tipo, exercicio_id, iniciada_em, reps_validas, reps_incompletas, velocidade_angular, precisao_pct) VALUES
    (1, 1, 'exercicio', 1, '2026-11-16T19:10:00', 12, 3, 138.0, 80),
    (2, 1, 'exercicio', 2, '2026-11-17T19:05:00',  8, 4, 112.0, 67),
    (3, 1, 'exercicio', 3, '2026-11-18T18:50:00', 10, 2,  96.0, 83),
    (4, 1, 'exercicio', 4, '2026-11-19T19:20:00',  9, 1,  74.0, 90),
    (5, 1, 'exercicio', 5, '2026-11-20T19:15:00', 10, 5, 101.0, 67),
    (6, 1, 'circuito',  NULL, '2026-11-21T19:30:00', 28, 4, 118.0, 88);

-- Etapas do circuito (sessão 6)
INSERT INTO sessao_etapas (sessao_id, ordem, exercicio_id, meta_reps, reps_validas) VALUES
    (6, 1, 1, 10, 10),
    (6, 2, 2,  8,  8),
    (6, 3, 3, 10, 10);

-- Biblioteca de vídeos de exemplo: arquivos livres do Wikimedia Commons (hospedados lá, com crédito ao autor e
-- licença Creative Commons no título). Publicados pelo professor de teste; os professores reais substituem ou
-- complementam esta lista pela aba "Professores" (ou apagando as linhas abaixo).
INSERT INTO videos_professores (exercicio_id, professor_id, titulo, url, criado_em) VALUES
    (1, 2, 'Agachamento: demonstração (FitnessScape, Wikimedia Commons, CC BY 3.0)',
        'https://upload.wikimedia.org/wikipedia/commons/5/5c/Squat_-_exercise_demonstration_video.webm', '2026-11-21 20:00:00'),
    (2, 2, 'Flexão de braço: séries intervaladas (Taco fleur, Wikimedia Commons, CC BY-SA 4.0)',
        'https://upload.wikimedia.org/wikipedia/commons/9/98/Interval_Push-ups.webm', '2026-11-21 20:01:00'),
    (3, 2, 'Rosca direta: barra EZ e barra reta (Colossus Fitness, Wikimedia Commons, CC BY 3.0)',
        'https://upload.wikimedia.org/wikipedia/commons/e/ec/Video_of_EZ_Bar_Curl_and_Straight_Bar_Curl.webm', '2026-11-21 20:02:00'),
    (5, 2, 'Afundo: passada à frente (Skhulile Mthiyane, Wikimedia Commons, CC BY-SA 4.0)',
        'https://upload.wikimedia.org/wikipedia/commons/0/02/Forward_lunge_training.webm', '2026-11-21 20:03:00');
