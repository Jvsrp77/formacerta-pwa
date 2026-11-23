/**
 * SERVIÇO — CLIENTE DA API (backend Python + SQLite)
 * ---------------------------------------------------------------
 * Fala com o servidor de backend/app.py. Quando o app é aberto sem
 * esse servidor (por exemplo, no GitHub Pages ou com
 * `python -m http.server`), `checkBackend()` devolve false e o
 * FormaCerta AI continua no modo local, usando só o localStorage.
 */

const TOKEN_KEY = 'formacerta_token';
const USER_KEY = 'formacerta_user';

let backendPromise = null;
let backendUp = false;
const listeners = new Set();

/** Consulta /api/health uma única vez; resolve true se o backend respondeu. */
export function checkBackend() {
  if (!backendPromise) {
    backendPromise = fetch('/api/health', { cache: 'no-store' })
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => { backendUp = Boolean(data && data.status === 'ok'); return backendUp; })
      .catch(() => false);
  }
  return backendPromise;
}

export const isBackendAvailable = () => backendUp;

export function getUser() {
  try { return JSON.parse(localStorage.getItem(USER_KEY)); } catch (e) { return null; }
}

export const isLoggedIn = () => Boolean(getUser() && localStorage.getItem(TOKEN_KEY));

export function onAuthChange(callback) { listeners.add(callback); }

function notify() { listeners.forEach((fn) => fn(getUser())); }

function clearAuth() {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(USER_KEY);
  notify();
}

/** Chamada JSON com o token de login. Lança Error (com .status) em respostas de erro. */
export async function api(path, { method = 'GET', body } = {}) {
  const headers = {};
  const token = localStorage.getItem(TOKEN_KEY);
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body !== undefined) headers['Content-Type'] = 'application/json';

  const res = await fetch(path, { method, headers, body: body !== undefined ? JSON.stringify(body) : undefined });
  if (res.status === 401 && token && path !== '/api/login') clearAuth(); // token expirado ou inválido
  if (res.status === 204) return null;

  const data = await res.json().catch(() => null);
  if (!res.ok) {
    const error = new Error((data && data.erro) || `Erro ${res.status}`);
    error.status = res.status;
    throw error;
  }
  return data;
}

export async function login(email, senha) {
  const data = await api('/api/login', { method: 'POST', body: { email, senha } });
  localStorage.setItem(TOKEN_KEY, data.token);
  localStorage.setItem(USER_KEY, JSON.stringify(data.usuario));
  notify();
  return data.usuario;
}

export async function logout() {
  try { await api('/api/logout', { method: 'POST' }); } catch (e) { /* o token local é removido de qualquer forma */ }
  clearAuth();
}
