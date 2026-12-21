import { api } from './api.js';
import { state } from './state.js';
import { $, $$, esc, icon, toast, withBusy } from './ui.js';

const routes = {
  dashboard: ['Dashboard', () => import('./pages/dashboard.js')],
  jobs: ['Jobs', () => import('./pages/jobs.js')],
  candidates: ['Candidates', () => import('./pages/candidates.js')],
  screening: ['AI Screening', () => import('./pages/screening.js')],
  shortlist: ['Shortlist', () => import('./pages/shortlist.js')],
  copilot: ['HireWise Guide', () => import('./pages/copilot.js')],
};
let current = null, cleanup = null, renderToken = 0;

export async function loadJobs() {
  try { state.set({ jobs: await api.jobs() }); } catch (e) { toast(e.message, 'error'); }
  if (!state.job && state.jobs.length) state.set({ jobId: state.jobs[0].id });
  paintJobSelect();
}
function paintJobSelect() {
  const sel = $('#job-select');
  sel.innerHTML = state.jobs.length
    ? state.jobs.map(j => `<option value="${j.id}" ${j.id === state.jobId ? 'selected' : ''}>${esc(j.title)}</option>`).join('')
    : '<option value="">No jobs yet</option>';
}

export async function navigate() {
  const name = (location.hash.replace(/^#\//, '') || 'dashboard').split('?')[0];
  const key = routes[name] ? name : 'dashboard';
  const [title, loader] = routes[key];
  const token = ++renderToken;
  $('#page-title').textContent = title;
  $$('#nav a').forEach(a => a.classList.toggle('active', a.dataset.route === key));
  $('#sidebar').classList.remove('open');
  cleanup?.(); cleanup = null;
  const view = $('#view');
  view.innerHTML = '<div class="grid"><div class="skeleton" style="height:90px"></div><div class="skeleton" style="height:260px"></div></div>';
  try {
    const mod = await loader();
    if (token !== renderToken) return;
    view.innerHTML = '';
    cleanup = (await mod.render(view)) || null;
    current = key;
  } catch (e) {
    console.error(e);
    view.innerHTML = `<div class="card card-pad"><h3>Something went wrong</h3><p class="sub">${esc(e.message)}</p></div>`;
  }
  window.scrollTo(0, 0);
}
export const refresh = () => navigate();

async function paintStatus() {
  const el = $('#sys-status');
  try {
    const s = await api.status(); state.set({ sysStatus: s });
    const llm = s.llm.configured, mongo = s.database.mode.startsWith('mongodb');
    el.innerHTML = `
      <div class="sys-row"><span><i class="dot ${llm ? 'ok' : 'warn'}"></i>LLM</span><b>${llm ? 'Groq · ' + s.llm.model.replace('-versatile', '') : 'Rule-based mode'}</b></div>
      <div class="sys-row"><span><i class="dot ${mongo ? 'ok' : 'warn'}"></i>Database</span><b>${mongo ? 'MongoDB Atlas' : 'In-memory'}</b></div>
      <div class="sys-row"><span><i class="dot ok"></i>Vector DB</span><b>Chroma · ${s.vector_store.backend || 'idle'}</b></div>`;
  } catch { el.innerHTML = '<div class="sys-row"><span><i class="dot warn"></i>API</span><b>Offline</b></div>'; }
}

async function boot() {
  document.documentElement.dataset.theme ||= 'light';
  $('#theme-btn').addEventListener('click', () => {
    const t = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
    document.documentElement.dataset.theme = t; try { localStorage.setItem('tl.theme', t); } catch {}
  });
  $('#menu-btn').addEventListener('click', () => $('#sidebar').classList.toggle('open'));
  $('#job-select').addEventListener('change', e => { state.set({ jobId: e.target.value }); refresh(); });
  const bt = $('#blind-toggle');
  const syncBlind = () => bt.setAttribute('aria-pressed', state.blind);
  syncBlind();
  bt.addEventListener('click', () => { state.set({ blind: !state.blind }); syncBlind(); toast(state.blind ? 'Blind review on – names and contact details hidden' : 'Blind review off'); refresh(); });
  window.addEventListener('hashchange', navigate);
  await Promise.all([paintStatus(), loadJobs()]);
  navigate();
}
boot().catch(e => { console.error(e); toast(e.message, 'error'); });
