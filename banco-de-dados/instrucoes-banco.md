# Banco de dados — FormaCerta AI

SGBD: **SQLite 3** (arquivo único, sem servidor; módulo `sqlite3` da biblioteca padrão do Python).

| Arquivo | Conteúdo |
|---|---|
| `schema.sql` | Estrutura: 6 tabelas, chaves primárias/estrangeiras, restrições `CHECK`/`UNIQUE` e índices |
| `seed.sql` | Dados iniciais: 5 exercícios, 2 contas de teste, 6 sessões fictícias (1 circuito com 3 etapas) e 4 vídeos de exemplo |
| `backup.sql` | Dump completo (estrutura + dados) gerado por `db_tool.py dump` |
| `diagrama-er.png` | Diagrama entidade-relacionamento |

## Contas de teste (dados fictícios)

| Perfil | E-mail | Senha |
|---|---|---|
| aluno | aluno@teste.com | aluno123 |
| professor | professor@teste.com | prof123 |

No banco, as senhas ficam como hash PBKDF2-SHA256 (600 mil iterações, sal aleatório), nunca em texto puro.

## Criar o banco do zero

Na primeira execução de `python backend/app.py` o banco é criado e populado automaticamente. Para fazer manualmente (a partir da raiz do projeto):

```
python backend/db_tool.py init      # cria backend/formacerta.db (schema.sql + seed.sql) se ainda não existir
python backend/db_tool.py reset     # apaga e recria (volta ao estado inicial)
```

Alternativa com a CLI do SQLite: `sqlite3 formacerta.db < schema.sql` e depois `sqlite3 formacerta.db < seed.sql`.

## Backup (dump) e restauração

```
python backend/db_tool.py dump banco-de-dados/backup.sql      # gera o dump
python backend/db_tool.py restore banco-de-dados/backup.sql   # recria o banco a partir do dump
```

A restauração desliga as chaves estrangeiras durante a carga e, ao final, confere a integridade (`PRAGMA foreign_key_check`).
Para usar outro arquivo de banco, defina `DB_PATH` (ver `.env.example`).

## Tabelas

- `usuarios` — contas (perfil `aluno` ou `professor`, e-mail único, hash da senha).
- `tokens` — logins ativos; guarda só o **hash SHA-256** do token, com data de expiração.
- `exercicios` — catálogo dos 5 exercícios (articulação, faixa angular ideal, direção).
- `sessoes` — cada treino salvo: repetições válidas/incompletas, velocidade angular média, precisão; `tipo` = `exercicio` ou `circuito`.
- `sessao_etapas` — etapas de uma sessão de circuito (ordem, exercício, meta e repetições feitas).
- `videos_professores` — links de vídeo publicados por professores para cada exercício.

Relações (1 — N): usuarios→sessoes, usuarios→tokens, usuarios→videos_professores, exercicios→sessoes, exercicios→sessao_etapas, exercicios→videos_professores, sessoes→sessao_etapas.

## Privacidade

O banco guarda apenas **métricas agregadas** (contagens, velocidade, precisão). Imagens e vídeo da câmera nunca saem do navegador.
