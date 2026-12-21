import { api } from '../api.js';
import { state } from '../state.js';
import { $, esc, icon, ring, empty, toast, withBusy, STATUS, REC, ago, displayName } from '../ui.js';
import { loadJobs, refresh } from '../app.js';

export async function render(view) {
  const o = await api.overview(state.jobId || undefined);
  const t = o.totals, max = Math.max(...o.score_distribution.map(d => d.count), 1), fmax = Math.max(...o.funnel.map(f => f.count), 1);
  const fresh = !t.jobs && !t.candidates;
  const tierTotal = Object.values(o.tiers).reduce((a, b) => a + b, 0);
  const donut = () => {
    const cols = { strong_match: 'var(--strong)', good_match: 'var(--good)', partial_match: 'var(--partial)', weak_match: 'var(--weak)' };
    let off = 0; const c = 2 * Math.PI * 15.9;
    return `<svg viewBox="0 0 36 36" style="width:130px;height:130px;transform:rotate(-90deg)"><circle cx="18" cy="18" r="15.9" fill="none" stroke="var(--line)" stroke-width="4"/>${Object.entries(o.tiers).map(([k, v]) => { if (!v) return ''; const len = v / tierTotal * c; const s = `<circle cx="18" cy="18" r="15.9" fill="none" stroke="${cols[k]}" stroke-width="4" stroke-dasharray="${len - .6} ${c}" stroke-dashoffset="${-off}"/>`; off += len; return s; }).join('')}</svg>`;
  };

  view.innerHTML = `
    <div class="page-h"><div><h1 style="font-family:var(--serif);font-weight:400;font-size:34px">Good ${new Date().getHours() < 12 ? 'morning' : new Date().getHours() < 18 ? 'afternoon' : 'evening'}, recruiter</h1>
      <p>Your agentic screening pipeline at a glance – from raw resumes to evidence-backed shortlists.</p></div>
      ${fresh ? '' : `<a class="btn primary" href="#/screening">${icon('spark')} Open AI screening</a>`}</div>
    ${fresh ? `<div class="card card-pad" style="margin-bottom:16px"><div class="card-h"><h3>Get started in three steps</h3><button class="btn" id="seed" data-busy="Loading demo…">${icon('spark')} Load demo data</button></div>
      <div class="steps"><div class="step"><div><b>Create a job</b><div class="sub">Paste a job description – AI extracts must-have skills, experience and education.</div></div></div>
      <div class="step"><div><b>Upload resumes</b><div class="sub">PDF, DOCX or TXT. Profiles are parsed, normalised and embedded into the vector database.</div></div></div>
      <div class="step"><div><b>Run AI screening</b><div class="sub">A LangGraph agent matches, retrieves evidence, reasons, self-verifies quotes and ranks everyone.</div></div></div></div></div>` : ''}
    <div class="kpis">
      ${[['Open jobs', t.jobs, 'job'], ['Candidates in pool', t.candidates, 'users'], ['AI-screened', t.screened, 'rank'], ['Shortlisted', t.shortlisted, 'check']].map(([l, v, i]) => `<div class="card kpi"><div class="ic">${icon(i)}</div><div class="l">${l}</div><div class="v num">${v}</div></div>`).join('')}
    </div>
    <div class="grid g2" style="margin-bottom:16px">
      <div class="card card-pad"><div class="card-h"><h3>Hiring funnel</h3><span class="sub">${state.job ? esc(state.job.title) : 'All jobs'}</span></div>
        ${o.funnel.map(f => `<div class="funnel-row"><span class="sub">${f.stage}</span><div class="bar"><i style="width:${f.count / fmax * 100}%"></i></div><b class="num">${f.count}</b></div>`).join('')}</div>
      <div class="card card-pad"><div class="card-h"><h3>Score distribution</h3><span class="sub">default weights</span></div>
        <div class="hist">${o.score_distribution.map((d, i) => `<div><b class="num">${d.count || ''}</b><i class="${i >= 7 ? 'hi' : ''}" style="height:${d.count / max * 100}%"></i>${d.range.split('-')[0]}</div>`).join('')}</div></div>
    </div>
    <div class="grid g3">
      <div class="card card-pad"><div class="card-h"><h3>Match quality</h3></div>
        ${tierTotal ? `<div class="row" style="gap:20px">${donut()}<div style="display:grid;gap:8px;font-size:13px">${Object.entries(o.tiers).map(([k, v]) => `<div class="row" style="gap:8px"><span class="badge ${k}" style="min-width:104px;justify-content:center">${REC[k].label}</span><b class="num">${v}</b></div>`).join('')}</div></div>` : '<p class="sub">No screening results yet.</p>'}</div>
      <div class="card card-pad"><div class="card-h"><h3>Most common skills in pool</h3></div>
        ${o.top_skills.length ? o.top_skills.slice(0, 8).map(s => `<div class="funnel-row" style="grid-template-columns:110px 1fr 28px;margin:7px 0"><span style="font-weight:550">${esc(s.skill)}</span><div class="bar"><i style="width:${s.count / o.top_skills[0].count * 100}%"></i></div><b class="num sub">${s.count}</b></div>`).join('') : '<p class="sub">Upload resumes to see skills.</p>'}</div>
      <div class="card card-pad"><div class="card-h"><h3>Recent decisions</h3></div>
        ${o.recent_decisions.length ? o.recent_decisions.slice(0, 6).map(d => `<div class="list-row"><span class="badge ${d.status}">${STATUS[d.status]}</span><div style="flex:1;min-width:0"><b>${esc(displayName(d.name, d.candidate_id))}</b><div class="sub" style="font-size:12px">${esc(d.job || '')}</div></div><span class="sub" style="font-size:12px">${ago(d.at)}</span></div>`).join('') : '<p class="sub">Decisions you make are logged here with a full audit trail.</p>'}</div>
    </div>`;

  $('#seed', view)?.addEventListener('click', async e => {
    try {
      const r = await withBusy(e.currentTarget, () => api.seedDemo());
      await loadJobs(); state.set({ jobId: r.job_id }); toast(`Demo loaded: 1 job, ${r.candidates_total} candidates`);
      location.hash = '#/screening';
    } catch (er) { toast(er.message, 'error'); }
  });
}
