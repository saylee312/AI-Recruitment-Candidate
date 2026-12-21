import { api } from '../api.js';
import { state } from '../state.js';
import { $, $$, esc, icon, ring, avatar, displayName, empty, toast, STATUS, fmtDate, recBadge, redactIdentity } from '../ui.js';
import { openCandidateDetail } from './candidate-detail.js';

const COLS = [['pending', 'Pending review'], ['shortlisted', 'Shortlisted'], ['interview', 'Interview'], ['on_hold', 'On hold'], ['rejected', 'Rejected']];

export async function render(view) {
  const job = state.job;
  if (!job) { view.innerHTML = empty('job', 'Select a job', 'The shortlist board shows decisions for the active job.', '<a class="btn primary" href="#/jobs">Go to Jobs</a>'); return; }
  let data, audit = [];
  const load = async () => { [data, audit] = await Promise.all([api.board(job.id), api.audit(job.id)]); paint(); };

  function paint() {
    const total = Object.values(data.counts).reduce((a, b) => a + b, 0);
    view.innerHTML = `
      <div class="page-h"><div><h1 style="font-family:var(--serif);font-weight:400;font-size:34px">Shortlist</h1><p>${esc(job.title)} · drag candidates between columns or open a profile to record a decision with a reason. Every change is audited.</p></div>
        <div class="row"><a class="btn" href="${api.exportUrl(job.id, true, state.blind)}">${icon('download')} Export shortlist (CSV)</a><a class="btn" href="${api.exportUrl(job.id, false, state.blind)}">${icon('download')} Export all</a></div></div>
      ${!total ? `<div class="card">${empty('check', 'Nothing to review yet', 'Run AI screening for this job and candidates will appear here.', '<a class="btn primary" href="#/screening">Open AI screening</a>')}</div>` : `
      <div class="board">${COLS.map(([k, l]) => `<div class="col" data-col="${k}"><div class="col-h"><span>${l}</span><span class="n num">${data.counts[k]}</span></div>
        ${data.columns[k].map(r => `<div class="k-card" draggable="true" data-id="${r.candidate_id}" data-status="${k}">
          <div class="t"><div class="row" style="gap:10px;min-width:0">${avatar(r.name, r.candidate_id)}<div style="min-width:0"><b style="display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(displayName(r.name, r.candidate_id))}</b><span class="sub" style="font-size:12px">#${r.rank} · ${r.years ?? 0} yrs</span></div></div>${ring(r.overall, 44)}</div>
          <div style="margin-top:8px">${recBadge(r.recommendation, r.knockout)}</div>
          ${r.missing_must.length ? `<div class="chips" style="margin-top:8px">${r.missing_must.slice(0, 3).map(s => `<span class="chip miss">${esc(s)}</span>`).join('')}</div>` : ''}</div>`).join('') || '<div class="sub" style="text-align:center;padding:24px 0;opacity:.7">Drop here</div>'}</div>`).join('')}</div>
      <div class="card card-pad" style="margin-top:20px"><div class="card-h"><h3>Decision audit trail</h3><span class="sub">${audit.length} event${audit.length === 1 ? '' : 's'}</span></div>
        ${audit.length ? audit.slice(0, 12).map(a => `<div class="list-row"><span class="badge ${a.status}">${STATUS[a.status]}</span><div style="flex:1"><b>${esc(displayName(a.name, a.candidate_id))}</b>${a.note ? `<span class="sub"> – ${esc(redactIdentity(a.note, { name: a.name }))}</span>` : ''}</div><span class="sub" style="font-size:12px">${esc(a.reviewer)} · ${fmtDate(a.at)}</span></div>`).join('') : '<p class="sub">No decisions recorded yet.</p>'}</div>`}`;
    let dragId = null;
    $$('.k-card', view).forEach(c => {
      c.addEventListener('dragstart', e => { dragId = c.dataset.id; c.classList.add('drag'); e.dataTransfer.effectAllowed = 'move'; });
      c.addEventListener('dragend', () => c.classList.remove('drag'));
      c.addEventListener('click', () => openCandidateDetail(job.id, c.dataset.id, load));
    });
    $$('.col', view).forEach(col => {
      col.addEventListener('dragover', e => { e.preventDefault(); col.classList.add('over'); });
      col.addEventListener('dragleave', () => col.classList.remove('over'));
      col.addEventListener('drop', async e => {
        e.preventDefault(); col.classList.remove('over');
        const st = col.dataset.col; if (!dragId) return;
        try { await api.decide(job.id, dragId, { status: st }); toast(`Moved to ${STATUS[st]}`); load(); } catch (er) { toast(er.message, 'error'); }
      });
    });
  }
  await load();
}
