/**
 * FUNCIONALIDADE — HISTÓRICO DE SESSÕES
 * ---------------------------------------------------------------
 * Toda sessão é gravada no localStorage (funciona sem servidor). Com
 * login, ela também é enviada ao banco de dados (backend/app.py) e a
 * aba "Desempenho & VBT" passa a mostrar o histórico da conta.
 * Guarda no máximo MAX_STORED_SESSIONS registros locais.
 *
 * Formato de um registro (tela):
 *   { id, date, exercise, good, bad, vbtSpeed, accuracy,
 *     type?: 'circuit', steps?: [{ label, good, target }] }
 */

import { analytics } from '../core/dom.js';
import { state } from '../core/state.js';
import { STORAGE_KEY, MAX_STORED_SESSIONS } from '../config/constants.js';
import { showToast } from '../feedback/toast.js';
import { api, isLoggedIn, getUser } from '../services/api.js';

/** Histórico da conta lido do banco na última renderização (só com login). */
let serverHistory = null;

/* ---------------------------------------------------------------
   Leitura e escrita locais
   --------------------------------------------------------------- */

function loadLocal() {
  try {
    return JSON.parse(localStorage.getItem(STORAGE_KEY) || '[]');
  } catch (e) {
    return []; // dado corrompido: recomeça vazio em vez de quebrar a aba
  }
}

function persist(history) {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(history.slice(0, MAX_STORED_SESSIONS)));
}

/** Histórico visível agora: o da conta (banco) com login; senão o local. */
export function loadHistoryFromStorage() {
  return isLoggedIn() && serverHistory ? serverHistory : loadLocal();
}

/** Data/hora local no formato ISO sem fuso (o mesmo padrão guardado no banco). */
function localIso() {
  const now = new Date();
  return new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 19);
}

/* ---------------------------------------------------------------
   Banco de dados (somente com login)
   --------------------------------------------------------------- */

async function syncToServer(payload) {
  if (!isLoggedIn()) return;
  try {
    await api('/api/sessoes', { method: 'POST', body: payload });
    serverHistory = null; // força reler da conta na próxima exibição
    showToast('Sessão salva no banco de dados.', '🗄️');
  } catch (err) {
    showToast(`Sessão salva só neste dispositivo (${err.message}).`, '⚠️');
  }
}

/** Converte uma sessão do banco para o formato usado pela tabela. */
function fromServer(s) {
  const isCircuit = s.tipo === 'circuito';
  return {
    id: s.id,
    date: new Date(s.iniciada_em).toLocaleString('pt-BR'),
    exercise: isCircuit ? `Circuito (${s.etapas.length} exercícios)` : s.exercicio_nome,
    type: isCircuit ? 'circuit' : undefined,
    steps: isCircuit ? s.etapas.map(e => ({ label: e.exercicio_nome, good: e.reps_validas, target: e.meta_reps })) : undefined,
    good: s.reps_validas,
    bad: s.reps_incompletas,
    vbtSpeed: Math.round(s.velocidade_angular),
    accuracy: s.precisao_pct
  };
}

/* ---------------------------------------------------------------
   Gravação de sessões
   --------------------------------------------------------------- */

/** Grava a sessão de exercício único encerrada (chamado pela ETAPA 1). */
export function saveSessionToDatabase() {
  const history = loadLocal();
  const total = state.goodRepsCount + state.badRepsCount;
  const accuracy = Math.round((state.goodRepsCount / total) * 100) || 0;

  history.unshift({
    id: Date.now(),
    date: new Date().toLocaleString('pt-BR'),
    exercise: state.currentExercise.label,
    good: state.goodRepsCount,
    bad: state.badRepsCount,
    vbtSpeed: state.currentVbtSpeed,
    accuracy
  });
  persist(history);

  syncToServer({
    tipo: 'exercicio',
    exercicio: state.currentExerciseKey,
    iniciada_em: localIso(),
    reps_validas: state.goodRepsCount,
    reps_incompletas: state.badRepsCount,
    velocidade_angular: state.currentVbtSpeed || 0,
    precisao_pct: accuracy
  });
}

/** Grava o consolidado de um circuito concluído (chamado pelo Modo Circuito). */
export function saveCircuitSession(results, vbtSpeed) {
  const totalGood = results.reduce((sum, r) => sum + r.good, 0);
  const totalBad = results.reduce((sum, r) => sum + r.bad, 0);
  const accuracy = Math.round((totalGood / (totalGood + totalBad)) * 100) || 0;

  const history = loadLocal();
  history.unshift({
    id: Date.now(),
    date: new Date().toLocaleString('pt-BR'),
    type: 'circuit',
    exercise: `Circuito (${results.length} exercícios)`,
    steps: results,
    good: totalGood,
    bad: totalBad,
    vbtSpeed,
    accuracy
  });
  persist(history);

  syncToServer({
    tipo: 'circuito',
    iniciada_em: localIso(),
    reps_validas: totalGood,
    reps_incompletas: totalBad,
    velocidade_angular: vbtSpeed || 0,
    precisao_pct: accuracy,
    etapas: results.map(r => ({ exercicio: r.exercise, meta_reps: r.target, reps_validas: r.good }))
  });
}

/* ---------------------------------------------------------------
   Renderização da aba
   --------------------------------------------------------------- */

export async function renderHistoryTable() {
  let history = loadLocal();
  serverHistory = null;

  if (isLoggedIn()) {
    try {
      serverHistory = (await api('/api/sessoes')).map(fromServer);
      history = serverHistory;
    } catch (err) {
      showToast(`Não foi possível ler o banco (${err.message}). Mostrando o histórico local.`, '⚠️');
    }
  }

  renderSource();
  renderSummaryCards(history);

  if (history.length === 0) {
    analytics.tableBody.innerHTML =
      '<tr><td colspan="7" class="history-empty">Nenhum treino gravado ainda. Realize um exercício na aba "Análise Ao Vivo".</td></tr>';
    return;
  }

  analytics.tableBody.innerHTML = history.map(item => `
    <tr>
      <td style="font-family:var(--font-mono); font-size:12px;">${item.date}</td>
      <td><b>${item.exercise}</b>${renderCircuitBreakdown(item)}</td>
      <td style="color:var(--accent); font-weight:700;">${item.good}</td>
      <td style="color:var(--bad); font-weight:700;">${item.bad}</td>
      <td style="color:var(--cyan); font-weight:700;">${item.vbtSpeed || 0} °/s</td>
      <td style="font-family:var(--font-mono); font-weight:700;">${item.accuracy}%</td>
      <td><button type="button" class="btn btn-danger" data-delete-session="${item.id}" style="padding:4px 8px; font-size:11px;">Excluir</button></td>
    </tr>
  `).join('');
}

/** Indica de onde vêm os dados exibidos (banco de dados ou este dispositivo). */
function renderSource() {
  const user = getUser();
  const fromDb = Boolean(serverHistory && user);
  analytics.sourceBadge.textContent = fromDb ? `Banco de dados · ${user.nome}` : 'Este dispositivo';
  analytics.sourceBadge.className = 'history-source ' + (fromDb ? 'db' : 'local');
}

/** Linha extra detalhando os exercícios de uma sessão de circuito. */
function renderCircuitBreakdown(item) {
  if (item.type !== 'circuit' || !item.steps) return '';
  const detail = item.steps.map(s => `${s.label} (${s.good}/${s.target})`).join(' → ');
  return `<div style="font-size:11px; color:var(--muted); margin-top:3px;">${detail}</div>`;
}

function renderSummaryCards(history) {
  analytics.totalSessions.textContent = history.length;

  const totalVbt = history.reduce((sum, s) => sum + (s.vbtSpeed || 0), 0);
  const totalAccuracy = history.reduce((sum, s) => sum + (s.accuracy || 0), 0);

  analytics.avgVbt.textContent = (history.length > 0 ? Math.round(totalVbt / history.length) : 0) + ' °/s';
  analytics.accuracyScore.textContent = (history.length > 0 ? Math.round(totalAccuracy / history.length) : 0) + '%';
}

/* ---------------------------------------------------------------
   Ações do usuário
   --------------------------------------------------------------- */

async function deleteSession(id) {
  if (isLoggedIn() && serverHistory) {
    try {
      await api(`/api/sessoes/${id}`, { method: 'DELETE' });
    } catch (err) {
      showToast(err.message, '⚠️');
      return;
    }
  } else {
    persist(loadLocal().filter(item => item.id !== id));
  }
  await renderHistoryTable();
  showToast('Registro excluído.', '🗑');
}

async function clearHistory() {
  const onServer = isLoggedIn() && serverHistory;
  const question = onServer
    ? 'Deseja apagar TODO o histórico da sua conta no banco de dados?'
    : 'Deseja apagar o histórico de treinos VBT deste dispositivo?';
  if (!confirm(question)) return;

  if (onServer) {
    try {
      await api('/api/sessoes', { method: 'DELETE' });
    } catch (err) {
      showToast(err.message, '⚠️');
      return;
    }
  } else {
    localStorage.removeItem(STORAGE_KEY);
  }
  await renderHistoryTable();
  showToast('Histórico limpo.', '🗑');
}

export function initHistory() {
  analytics.clearHistoryBtn.addEventListener('click', clearHistory);

  // Delegação de evento: as linhas são recriadas a cada render, então
  // ouvimos no <tbody>, que é estável.
  analytics.tableBody.addEventListener('click', (event) => {
    const btn = event.target.closest('[data-delete-session]');
    if (btn) deleteSession(Number(btn.dataset.deleteSession));
  });
}
