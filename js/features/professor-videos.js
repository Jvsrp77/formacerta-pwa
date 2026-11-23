/**
 * FUNCIONALIDADE — VÍDEOS DE REFERÊNCIA DOS PROFESSORES
 * ---------------------------------------------------------------
 * Aba "Professores": galeria de vídeos que demonstram a execução
 * correta de cada exercício. Os vídeos ficam no banco de dados
 * (tabela videos_professores, via API do backend); somente contas de
 * perfil "professor" publicam e removem. Alunos apenas assistem.
 *
 * Sem o backend no ar a aba mostra um aviso, e o resto do app segue
 * funcionando normalmente.
 */

import { professors } from '../core/dom.js';
import { EXERCISES } from '../config/exercises.js';
import { showToast } from '../feedback/toast.js';
import { api, checkBackend, getUser, isBackendAvailable } from '../services/api.js';

function exerciseOptionsHtml(includeAll) {
  const options = Object.entries(EXERCISES).map(([key, ex]) => `<option value="${key}">${ex.label}</option>`);
  return (includeAll ? ['<option value="">Todos os exercícios</option>'] : []).concat(options).join('');
}

/** Escapa texto vindo do banco antes de colocá-lo em innerHTML (evita XSS). */
function esc(value) {
  return String(value).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

/** Monta o player adequado ao link: YouTube (incorporado), arquivo de vídeo ou link externo. */
function playerHtml(url) {
  const youtube = url.match(/^https?:\/\/(?:www\.|m\.)?(?:youtube\.com\/(?:watch\?(?:.*&)?v=|embed\/|shorts\/)|youtu\.be\/)([\w-]{11})/);
  if (youtube) {
    return `<iframe src="https://www.youtube-nocookie.com/embed/${youtube[1]}" title="Vídeo do professor" loading="lazy" allowfullscreen></iframe>`;
  }
  if (/\.(mp4|webm|ogg)(\?.*)?$/i.test(url) || url.startsWith('/videos/')) {
    return `<video controls preload="metadata" src="${esc(url)}"></video>`;
  }
  return `<a class="professor-video-link" href="${esc(url)}" target="_blank" rel="noopener noreferrer">▶ Assistir em nova aba</a>`;
}

function videoCardHtml(video, user) {
  const mine = user && user.perfil === 'professor' && user.id === video.professor_id;
  return `
    <div class="professor-video-card">
      ${playerHtml(video.url)}
      <div class="professor-video-info">
        <div class="professor-video-title">${esc(video.titulo)}</div>
        <div class="professor-video-meta">${esc(video.exercicio_nome)} · Prof. ${esc(video.professor)}</div>
        ${mine ? `<button type="button" class="btn btn-danger professor-video-remove" data-remove-video="${video.id}">Remover</button>` : ''}
      </div>
    </div>`;
}

async function renderGallery() {
  professors.gallery.innerHTML = '<div class="professor-gallery-loading">Carregando vídeos...</div>';
  try {
    const key = professors.exerciseFilter.value;
    const videos = await api('/api/videos' + (key ? `?exercicio=${encodeURIComponent(key)}` : ''));
    const user = getUser();
    professors.gallery.innerHTML = videos.length
      ? videos.map((v) => videoCardHtml(v, user)).join('')
      : '<div class="professor-gallery-empty">Nenhum vídeo publicado ainda para este exercício.</div>';
  } catch (err) {
    professors.gallery.innerHTML = `<div class="professor-gallery-empty">Não foi possível carregar os vídeos (${esc(err.message)}).</div>`;
  }
}

/** Mostra o aviso, ou a galeria (e o formulário, se for professor), conforme o estado. */
export async function refreshProfessorGallery() {
  await checkBackend();
  const online = isBackendAvailable();
  professors.setupWarning.hidden = online;
  professors.content.hidden = !online;
  if (!online) return;

  const user = getUser();
  const isProfessor = Boolean(user && user.perfil === 'professor');
  professors.publishPanel.hidden = !isProfessor;
  professors.loginHint.hidden = isProfessor;
  await renderGallery();
}

async function handleSubmit(event) {
  event.preventDefault();
  professors.formSubmitBtn.disabled = true;
  professors.formStatus.textContent = 'Publicando...';
  try {
    await api('/api/videos', {
      method: 'POST',
      body: {
        exercicio: professors.formExercise.value,
        titulo: professors.formTitle.value.trim(),
        url: professors.formUrl.value.trim()
      }
    });
    showToast('Vídeo publicado no banco de dados.', '🎓');
    professors.formTitle.value = '';
    professors.formUrl.value = '';
    await renderGallery();
  } catch (err) {
    showToast(err.message, '⚠️');
  } finally {
    professors.formSubmitBtn.disabled = false;
    professors.formStatus.textContent = '';
  }
}

async function handleRemove(event) {
  const btn = event.target.closest('[data-remove-video]');
  if (!btn || !confirm('Remover este vídeo da biblioteca?')) return;
  try {
    await api(`/api/videos/${btn.dataset.removeVideo}`, { method: 'DELETE' });
    showToast('Vídeo removido.', '🗑');
    await renderGallery();
  } catch (err) {
    showToast(err.message, '⚠️');
  }
}

export function initProfessorVideos() {
  professors.exerciseFilter.innerHTML = exerciseOptionsHtml(true);
  professors.formExercise.innerHTML = exerciseOptionsHtml(false);

  professors.exerciseFilter.addEventListener('change', renderGallery);
  professors.form.addEventListener('submit', handleSubmit);
  professors.gallery.addEventListener('click', handleRemove);

  refreshProfessorGallery();
}
