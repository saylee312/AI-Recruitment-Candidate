import { api } from '../api.js';
import { state } from '../state.js';
import { $, esc, icon, toast, empty, displayName } from '../ui.js';
import { openCandidateDetail } from './candidate-detail.js';

const SUGGEST = ['Who are the top 3 candidates?', 'Which required skills are scarce in our pool?', 'Who has experience building RAG pipelines?', 'Who has led engineering teams?', 'Which candidates know Kubernetes but not Kafka?'];

export async function render(view) {
  const history = [];
  view.innerHTML = `
    <div class="page-h"><div><h1 style="font-family:var(--serif);font-weight:400;font-size:34px">HireWise Guide</h1><p>Ask questions in plain language. HireWise Guide can rank candidates, search resumes, explain skill gaps or look up a candidate using your actual data.</p></div>
      <span class="chip brand">${icon('spark')} ${state.job ? esc(state.job.title) : 'All candidates'}</span></div>
    <div class="card chat"><div class="msgs" id="msgs"></div>
      <div><div class="sugg" id="sugg">${SUGGEST.map(s => `<button>${esc(s)}</button>`).join('')}</div>
      <form class="compose" id="form"><input class="input" id="q" placeholder="Ask HireWise Guide about your candidates…" autocomplete="off" aria-label="Question"><button class="btn primary" aria-label="Send">${icon('send')} Ask</button></form></div></div>`;
  const msgs = $('#msgs', view);
  const add = (role, html) => { const d = document.createElement('div'); d.className = `msg ${role}`; d.innerHTML = html; msgs.append(d); msgs.scrollTop = msgs.scrollHeight; return d; };
  add('bot', `<div class="bubble">Hi, I’m HireWise Guide. I can rank candidates, search resumes, explain skill gaps and compare people. ${state.job ? '' : '<br><b>Tip:</b> select a job (top bar) so I can use screening scores.'}</div>`);

  async function ask(q) {
    if (!q.trim()) return;
    add('user', `<div class="bubble">${esc(q)}</div>`);
    const t = add('bot', '<div class="bubble typing"><i></i><i></i><i></i></div>');
    try {
      const r = await api.ask({ question: q, job_id: state.jobId || null, history, blind: state.blind });
      history.push({ role: 'user', content: q }, { role: 'assistant', content: r.answer });
      t.innerHTML = `<div><div class="bubble">${esc(r.answer)}</div>
        <div class="row wrap" style="gap:6px;margin-top:8px"><span class="chip" title="Tool the agent chose">${icon('spark')} ${esc(r.tool.replace('_', ' '))}</span><span class="chip ${r.engine === 'groq' ? 'brand' : ''}">${r.engine === 'groq' ? 'Groq LLM' : 'Rule-based'}</span>
        ${r.sources.map(s => `<button class="chip ok" style="cursor:pointer" data-src="${s.candidate_id}">${esc(displayName(s.name, s.candidate_id))}${s.score != null ? ` · ${Math.round(s.score)}` : ''}</button>`).join('')}</div></div>`;
      t.querySelectorAll('[data-src]').forEach(b => b.addEventListener('click', () => state.jobId ? openCandidateDetail(state.jobId, b.dataset.src) : toast('Select a job to open screening reports', 'error')));
    } catch (e) { t.innerHTML = `<div class="bubble" style="color:var(--weak)">${esc(e.message)}</div>`; }
    msgs.scrollTop = msgs.scrollHeight;
  }
  $('#form', view).addEventListener('submit', e => { e.preventDefault(); const i = $('#q', view); const q = i.value; i.value = ''; ask(q); });
  $('#sugg', view).addEventListener('click', e => e.target.tagName === 'BUTTON' && ask(e.target.textContent));
}
