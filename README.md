# FormaCerta AI

Sistema web (PWA) de análise biomecânica de exercícios físicos em tempo real, com detecção de pose por visão computacional no navegador (sem sensores vestíveis) e um backend próprio com banco de dados para histórico de treinos e biblioteca de vídeos de professores.

Projeto de Engenharia da Computação — UNIVAP.

## Integrantes

- João Victor Silva Rocha Pinho
- Luiz Fernando Yano Issao Macedo

Orientador: Prof. Hélio Lourenço Esperidião Ferreira.

Disciplina: Projetos de Engenharia da Computação — turma EComp-8UNA.

## Funcionalidades

- Detecção de pose em tempo real via [MediaPipe Pose Landmarker](https://developers.google.com/mediapipe/solutions/vision/pose_landmarker) (BlazePose), executada no navegador por WebAssembly.
- Ângulos articulares e contagem automática de repetições válidas/incompletas para 5 exercícios: agachamento, flexão de braço, rosca direta, elevação lateral e afundo.
- Detecção de desvios posturais (joelho valgo, tronco/coluna, compensação de ombro).
- Velocidade angular (VBT) e perda de velocidade como indicador de fadiga.
- Feedback visual (HUD), sonoro e por voz; comandos de voz; modo circuito guiado; gravação do vídeo com HUD; exportação CSV/JSON; laudo biomecânico.
- **Contas e banco de dados:** login de aluno/professor; o histórico de sessões (exercício único e circuito) é salvo no banco e acompanha o usuário.
- **Biblioteca de vídeos dos professores:** professores publicam links (YouTube, arquivo de vídeo ou outra página) por exercício; alunos assistem.
- **Modo local:** sem o backend (ex.: GitHub Pages) o app continua funcionando, guardando o histórico no navegador (`localStorage`).
- PWA instalável, responsivo (desktop e celular).

## Tecnologias

- Frontend: HTML, CSS e JavaScript puro (ES Modules), sem framework e sem build.
- Visão computacional: [`@mediapipe/tasks-vision`](https://www.npmjs.com/package/@mediapipe/tasks-vision) (modelo e WASM carregados por CDN).
- APIs do navegador: `getUserMedia`, Canvas, Web Audio, Web Speech, MediaRecorder, `localStorage`, Service Worker.
- Backend: **Python 3.9+**, somente biblioteca padrão (`http.server` + `sqlite3`) — **não há dependências para instalar**.
- Banco de dados: **SQLite 3** (6 tabelas; ver `banco-de-dados/`).
- Segurança: senhas com PBKDF2-SHA256 (600 mil iterações), tokens guardados como hash SHA-256, consultas parametrizadas (contra SQL injection), limite de tentativas de login, lista de arquivos estáticos permitidos.

## Como executar

Requisitos: Python 3.9+ e um navegador atual (Chrome ou Edge recomendados). É preciso internet para carregar o modelo do MediaPipe.

```
python backend/app.py
```

Abra `http://127.0.0.1:8000`. Na primeira execução o banco `backend/formacerta.db` é criado e populado com `schema.sql` + `seed.sql`. Opções: `--port 8080`, `--host 0.0.0.0` (acesso por outro dispositivo; a câmera exige HTTPS fora do localhost) e `--reset-db` (volta o banco ao estado inicial). Variáveis opcionais em `.env` (modelo em `.env.example`).

### Contas de teste (dados fictícios)

| Perfil | E-mail | Senha |
|---|---|---|
| aluno | aluno@teste.com | aluno123 |
| professor | professor@teste.com | prof123 |

Use o botão de login no cabeçalho. O selo ao lado mostra "Banco conectado" ou "Modo local".

### Roteiro rápido de demonstração

1. Entrar como `aluno@teste.com`, escolher um exercício, iniciar a câmera (ou carregar um vídeo), fazer repetições e encerrar: a sessão aparece em "Desempenho & VBT" com o selo de banco.
2. Entrar como `professor@teste.com`, abrir "Professores" e publicar um vídeo (link do YouTube ou `.mp4`/`.webm`).

## Banco de dados

Arquivos em [`banco-de-dados/`](banco-de-dados/): `schema.sql`, `seed.sql`, `backup.sql`, `diagrama-er.png` e [`instrucoes-banco.md`](banco-de-dados/instrucoes-banco.md) (criar, popular, gerar dump e restaurar).

```
python backend/db_tool.py init | reset | dump <arquivo> | restore <arquivo>
```

## Testes

```
python -m unittest discover -s backend/tests
```

30 testes automatizados do backend (autenticação, injeção de SQL, limite de tentativas, validação de entradas, isolamento entre usuários, papéis aluno/professor, arquivos privados bloqueados, dump/restore). Os testes da lógica de análise em JavaScript ficam em `tests/` e rodam com Node 22+:

```
node --experimental-default-type=module tests/run_tests.mjs
```

## O pipeline de análise

Cinco etapas por quadro de vídeo. O arquivo [`js/pipeline/loop.js`](js/pipeline/loop.js) é o melhor ponto de partida.

| # | Etapa | Arquivo | Entrada → Saída |
|---|-------|---------|-----------------|
| 1 | Captura | `pipeline/etapa1-captura.js` | câmera ou arquivo de vídeo → frames |
| 2 | Detecção de pose | `pipeline/etapa2-deteccao-pose.js` | frame → 33 landmarks |
| 3 | Biomecânica | `pipeline/etapa3-biomecanica.js` | landmarks → ângulos, VBT, fadiga |
| 4 | Avaliação | `pipeline/etapa4-avaliacao.js` | medidas → veredito da repetição e desvio postural |
| 5 | Feedback | `pipeline/etapa5-feedback.js` | veredito → HUD, som e voz |

A etapa 4 é pura (não toca no DOM, som ou voz), o que permite testar as regras isoladamente.

## Estrutura do projeto

```
formacerta-pwa/
├── index.html, manifest.json, service-worker.js, icon-*.png
├── css/              estilos, na ordem da cascata (01-tokens … 06-responsive)
├── js/
│   ├── main.js       ponto de entrada
│   ├── config/       exercícios, constantes
│   ├── core/         DOM, estado, geometria
│   ├── pipeline/     as 5 etapas + loop.js
│   ├── render/       HUD, esqueleto 3D, gráficos
│   ├── feedback/     toast, áudio, voz, painéis
│   ├── features/     circuito, gravação, voz, histórico, exportação, laudo, login, vídeos dos professores
│   ├── services/     api.js (cliente da API do backend)
│   └── ui/           abas, seletor de exercício, calibração
├── backend/          app.py (API REST + arquivos estáticos), db.py, db_tool.py, tests/
├── banco-de-dados/   schema.sql, seed.sql, backup.sql, diagrama-er.png, instrucoes-banco.md
├── tests/            testes da lógica de análise (Node)
├── documentacao/     manual de uso e relatório final (PDF)
└── referencias/      referências (ABNT) e links consultados
```

## API (resumo)

`GET /api/health` · `POST /api/login` · `POST /api/logout` · `GET /api/me` · `GET /api/exercicios` · `GET/POST/DELETE /api/sessoes` · `GET /api/videos` · `POST/DELETE /api/videos` (somente professor). Rotas protegidas usam `Authorization: Bearer <token>`.

## Como adicionar um exercício

1. Inclua uma entrada em `js/config/exercises.js` e o `<option>` em `index.html`.
2. Adicione a linha correspondente na tabela `exercicios` (`seed.sql`).

## Limitações

- O modelo de pose é baixado por CDN: a análise precisa de internet na primeira carga.
- O reconhecimento de voz do Chrome envia o áudio a um serviço remoto do navegador.
- A análise é 2D (plano da câmera); a posição da câmera afeta os ângulos.
- A ferramenta apoia o treino e não substitui avaliação profissional.

## Licença

MIT — ver [LICENSE](LICENSE).
