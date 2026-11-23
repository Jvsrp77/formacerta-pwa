/**
 * FUNCIONALIDADE — LOGIN
 * ---------------------------------------------------------------
 * Botão "Entrar/Sair" no cabeçalho, selo de conexão com o banco e
 * janela de login. Só aparece quando o backend está no ar; sem ele
 * o app segue no modo local.
 */

import { auth } from '../core/dom.js';
import { checkBackend, isBackendAvailable, getUser, login, logout, onAuthChange } from '../services/api.js';
import { showToast } from '../feedback/toast.js';
import { renderHistoryTable } from './history.js';
import { refreshProfessorGallery } from './professor-videos.js';

function render() {
  const online = isBackendAvailable();
  const user = getUser();
  auth.badge.textContent = online ? 'Banco conectado' : 'Modo local';
  auth.badge.className = 'auth-badge ' + (online ? 'online' : 'offline');
  auth.button.hidden = !online;
  auth.button.textContent = user ? `${user.nome} · Sair` : 'Entrar';
  auth.button.title = user ? `Perfil: ${user.perfil}` : 'Entrar para salvar o histórico no banco de dados';
}

function openModal() {
  auth.error.textContent = '';
  auth.modal.classList.add('active');
  auth.email.focus();
}

function closeModal() {
  auth.modal.classList.remove('active');
  auth.password.value = '';
}

export async function initAuth() {
  await checkBackend();
  render();

  onAuthChange(() => {
    render();
    renderHistoryTable();
    refreshProfessorGallery();
  });

  auth.button.addEventListener('click', async () => {
    if (getUser()) {
      await logout();
      showToast('Sessão encerrada.', '👋');
    } else {
      openModal();
    }
  });

  auth.closeBtn.addEventListener('click', closeModal);
  auth.modal.addEventListener('click', (event) => { if (event.target === auth.modal) closeModal(); });

  auth.form.addEventListener('submit', async (event) => {
    event.preventDefault();
    auth.submit.disabled = true;
    auth.error.textContent = '';
    try {
      const user = await login(auth.email.value.trim(), auth.password.value);
      closeModal();
      showToast(`Olá, ${user.nome}!`, '🔓');
    } catch (err) {
      auth.error.textContent = err.message;
    } finally {
      auth.submit.disabled = false;
    }
  });
}
