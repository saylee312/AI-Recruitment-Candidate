import { api } from '../api.js';
import { state, DEFAULT_WEIGHTS } from '../state.js';
import { $, $$, esc, icon, ring, bar, recBadge, statusBadge, avatar, displayName, empty, skeleton, toast, withBusy, debounce, tagInput, openModal, closeModal, COMP, scoreCls, REC, redactIdentity } from '../ui.js';
import { openCandidateDetail } from './candidate-detail.js';

const PRESETS = {
  Balanced: DEFAULT_WEIGHTS,
  'Skills first': { skills: 60, experience: 15, semantic: 10, education: 5, quality: 10 },
  'Experience first': { skills: 25, experience: 45, semantic: 10, education: 5, quality: 15 },
  'AI judgement': { skills: 25, experience: 15, semantic: 10, education: 5, quality: 45 },
};

export async function render(view) {
  const job = state.job;
  if (!job) {
    view.innerHTML = empty('job', 'Create a job first', 'AI screening compares every candidate against a job’s requirements.', '<a class="btn primary" href="#/jobs">Go to Jobs</a>');
    return;
  }
  let rows = [], selected = new Set(), tab = 'ranking', gap = null, polling = null;
  let filters = { min_score: 0, required_skills: [], status: '' };
  let pool = (await api.candidates({ limit: 1 })).total;

  view.innerHTML = `
    <div class="page-h">
      <div><h1 style="font-family:var(--serif);font-weight:400;font-size:34px">${esc(job.title)}</h1>
        <p>${esc(job.company || '')}${job.company ? ' · ' : ''}${job.min_years_experience}+ yrs · ${job.must_have_skills.length} must-have skills · <span id="pool-info"></span></p></div>
      <div class="row wrap">
        <a class="btn" id="export" href="${api.exportUrl(job.id, true, state.blind)}">${icon('download')} Export shortlist</a>
        <button class="btn primary" id="run" data-busy="Starting…">${icon('spark')} Run AI screening</button>
      </div>
    </div>
    <div id="run-banner"></div>
    <div class="tabs"><button class="tab active" data-t="ranking">Ranked candidates</button><button class="tab" data-t="gap">Talent-pool skill gap</button></div>
    <div id="pane"></div>`;

  const poolInfo = () => $('#pool-info', view).textContent = `${pool} in pool · ${rows.length} screened`;
  const paneEl = $('#pane', view);

  // ---------------- ranking pane
  function rankingShell() {
    paneEl.innerHTML = `
    <div class="screen-grid">
      <div class="side-panel">
        <div class="card card-pad">
          <div class="card-h" style="margin-bottom:6px"><h3>Scoring weights</h3><button class="btn ghost sm" id="reset-w">Reset</button></div>
          <p class="sub" style="margin:0 0 8px">Drag to re-rank instantly – no new AI calls needed.</p>
          <div class="preset">${Object.keys(PRESETS).map(p => `<button class="btn sm" data-preset="${p}">${p}</button>`).join('')}</div>
          <div id="sliders"></div>
        </div>
        <div class="card card-pad">
          <div class="card-h" style="margin-bottom:6px"><h3>Filters</h3></div>
          <div class="slider-row"><div class="t">Minimum score <span id="min-v">${filters.min_score}</span></div><input type="range" id="min-score" min="0" max="90" step="5" value="${filters.min_score}"></div>
          <label class="f" style="margin-top:10px">Must have skills <div class="tag-input" id="req-skills"></div></label>
          <label class="f" style="margin-top:12px">Decision status<select class="select" id="f-status"><option value="">All</option><option value="pending">Pending</option><option value="shortlisted">Shortlisted</option><option value="interview">Interview</option><option value="on_hold">On hold</option><option value="rejected">Rejected</option></select></label>
        </div>
      </div>
      <div class="card" id="list" style="overflow:hidden"></div>
    </div>`;
    paintSliders();
    const ti = tagInput($('#req-skills', view), filters.required_skills, 'ok');
    const tiRoot = $('#req-skills', view);
    const syncSkills = debounce(() => { filters.required_skills = ti.get(); load(); }, 350);
    new MutationObserver(syncSkills).observe(tiRoot, { childList: true });
    $('#min-score', view).addEventListener('input', e => { filters.min_score = +e.target.value; $('#min-v', view).textContent = e.target.value; load(); });
    $('#f-status', view).addEventListener('change', e => { filters.status = e.target.value; load(); });
    $('#reset-w', view).addEventListener('click', () => setWeights({ ...DEFAULT_WEIGHTS }));
    $$('[data-preset]', view).forEach(b => b.addEventListener('click', () => setWeights({ ...PRESETS[b.dataset.preset] })));
  }

  function setWeights(w) { state.set({ weights: w }); paintSliders(); load(); }
  function paintSliders() {
    const w = state.weights, tot = Object.values(w).reduce((a, b) => a + b, 0) || 1;
    $('#sliders', view).innerHTML = Object.entries(COMP).map(([k, [label]]) => `
      <div class="slider-row"><div class="t">${label}<span class="num" data-pct="${k}">${Math.round(w[k] / tot * 100)}%</span></div>
      <input type="range" min="0" max="100" value="${w[k]}" data-w="${k}" aria-label="${label} weight"></div>`).join('');
    $$('[data-w]', view).forEach(r => r.addEventListener('input', () => {
      state.weights[r.dataset.w] = +r.value; state.set({ weights: { ...state.weights } });
      const t = Object.values(state.weights).reduce((a, b) => a + b, 0) || 1;
      $$('[data-pct]', view).forEach(p => p.textContent = Math.round(state.weights[p.dataset.pct] / t * 100) + '%');
      load();
    }));
  }

  const row = r => {
    const dn = displayName(r.name, r.candidate_id);
    return `<div class="cand ${r.rank <= 3 ? 'top3' : ''}" data-id="${r.candidate_id}" tabindex="0" role="button" aria-label="Open ${esc(dn)}">
      <input type="checkbox" class="cmp-check" data-sel="${r.candidate_id}" ${selected.has(r.candidate_id) ? 'checked' : ''} aria-label="Select for comparison">
      ${avatar(r.name, r.candidate_id)}
      <div style="min-width:0">
        <h4>${esc(dn)} ${recBadge(r.recommendation, r.knockout)} ${r.status !== 'pending' ? statusBadge(r.status) : ''}${r.flags ? `<span class="chip part" title="${r.flags} flag(s) to verify">${icon('warn')} ${r.flags}</span>` : ''}</h4>
        <div class="hl">${esc(redactIdentity(r.headline || '', { name: r.name }))} · ${r.years ?? 0} yrs</div>
        <div class="chips">
          ${r.matched_must.map(s => `<span class="chip ok">${esc(s)}</span>`).join('')}
          ${r.partial_must.map(s => `<span class="chip part" title="Only related experience">${esc(s)}</span>`).join('')}
          ${r.missing_must.map(s => `<span class="chip miss" title="Missing must-have">${esc(s)}</span>`).join('')}
        </div>
        <div class="mini">${Object.keys(COMP).map(k => `<div title="${COMP[k][0]}: ${r.components[k].toFixed(0)}">${bar(r.components[k])}${COMP[k][1]}</div>`).join('')}</div>
      </div>
      <div class="cand-r">
        <div class="qa" role="group" aria-label="Quick decision">
          <button class="y ${r.status === 'shortlisted' ? 'on' : ''}" data-dec="shortlisted" title="Shortlist" aria-label="Shortlist">${icon('check')}</button>
          <button class="h ${r.status === 'on_hold' ? 'on' : ''}" data-dec="on_hold" title="Put on hold" aria-label="Hold">${icon('pause')}</button>
          <button class="n ${r.status === 'rejected' ? 'on' : ''}" data-dec="rejected" title="Reject" aria-label="Reject">${icon('x')}</button>
        </div>
        <div style="display:grid;justify-items:center;gap:2px"><div class="rank ${r.rank <= 3 ? 'top' : ''}" style="font-size:15px">#${r.rank}</div>${ring(r.overall, 62)}</div>
      </div>
    </div>`;
  };

  function paintList() {
    const list = $('#list', view); if (!list) return;
    if (!rows.length) {
      list.innerHTML = empty('rank', 'No candidates match', filters.min_score || filters.required_skills.length || filters.status ? 'Loosen the filters to see more candidates.' : 'Run AI screening to rank your candidates.');
      return;
    }
    list.innerHTML = `<div class="row spread" style="padding:12px 18px;border-bottom:1px solid var(--line);background:var(--surface-2)"><span class="sub"><b style="color:var(--ink)">${rows.length}</b> candidates · sorted by weighted score</span><span class="sub hide-sm">S Skills · E Experience · M Semantic · Ed Education · Q AI quality</span></div>` + rows.map(row).join('');
    $$('.cand', list).forEach(el => {
      const id = el.dataset.id;
      const open = () => openCandidateDetail(job.id, id, load);
      el.addEventListener('click', e => { if (!e.target.closest('button,input')) open(); });
      el.addEventListener('keydown', e => { if (e.key === 'Enter' && e.target === el) open(); });
      $('[data-sel]', el).addEventListener('change', e => { e.target.checked ? selected.add(id) : selected.delete(id); cmpBar(); });
      $$('[data-dec]', el).forEach(b => b.addEventListener('click', async () => {
        const r = rows.find(x => x.candidate_id === id), st = b.dataset.dec === r.status ? 'pending' : b.dataset.dec;
        try { await api.decide(job.id, id, { status: st }); toast(`${displayName(r.name, id)} → ${st === 'pending' ? 'Pending' : st.replace('_', ' ')}`); load(); } catch (er) { toast(er.message, 'error'); }
      }));
    });
  }

  async function load() {
    try {
      const w = state.weights;
      const res = await api.rerank(job.id, { weights: w, ...filters, status: filters.status || null });
      rows = res.ranking; paintList(); poolInfo();
    } catch (e) { toast(e.message, 'error'); }
  }
  const loadDebounced = debounce(load, 120);
  // sliders call load() – coalesce rapid events
  const _load = load; load = loadDebounced; // eslint-disable-line no-func-assign

  function cmpBar() {
    $('#cmp-bar')?.remove();
    if (selected.size < 2) return;
    const el = document.createElement('div'); el.id = 'cmp-bar'; el.className = 'cmp-bar';
    el.innerHTML = `<span><b>${selected.size}</b> selected</span><button class="btn sm" id="cmp-clear" style="background:transparent;color:inherit;border-color:#fff3">Clear</button><button class="btn sm primary" id="cmp-go" ${selected.size > 4 ? 'disabled' : ''}>Compare${selected.size > 4 ? ' (max 4)' : ''}</button>`;
    document.body.append(el);
    $('#cmp-clear', el).onclick = () => { selected.clear(); $$('.cmp-check', view).forEach(c => c.checked = false); cmpBar(); };
    $('#cmp-go', el).onclick = e => compare(e.currentTarget);
  }

  async function compare(btn) {
    try {
      const res = await withBusy(btn, () => api.compare({ job_id: job.id, candidate_ids: [...selected], weights: state.weights, blind: state.blind }));
      const C = res.candidates;
      openModal(`<div class="modal-h"><div><h3 style="font-size:18px">Head-to-head comparison</h3><div class="sub">${res.source === 'llm' ? 'Verdict by Groq LLM' : 'Rule-based verdict'} · computed with your current weights</div></div><button class="icon-btn" data-close aria-label="Close">${icon('x')}</button></div>
      <div class="modal-b">
        <div class="insight" style="background:var(--brand-50);color:var(--brand-ink)">${icon('spark')}<span>${esc(res.verdict)}</span></div>
        <div class="cmp-cols" style="grid-template-columns:repeat(${C.length},1fr)">${C.map(c => `
          <div class="cmp-col ${c.candidate_id === res.winner ? 'win' : ''}">
            <div class="row" style="gap:12px">${avatar(c.name, c.candidate_id)}<div style="min-width:0"><b>${esc(displayName(c.name, c.candidate_id))}</b><div class="sub">${c.years} yrs · #${c.rank}</div></div></div>
            <div class="row spread">${ring(c.overall, 64)}${c.candidate_id === res.winner ? '<span class="chip ok">Best fit</span>' : ''}</div>
            ${Object.entries(c.components).map(([k, v]) => `<div><div class="row spread sub" style="font-size:12px"><span>${COMP[k][0]}</span><b class="num" style="color:var(--ink)">${v.toFixed(0)}</b></div>${bar(v)}</div>`).join('')}
            <div class="chips">${c.matched_must.map(s => `<span class="chip ok">${esc(s)}</span>`).join('')}${c.missing_must.map(s => `<span class="chip miss">${esc(s)}</span>`).join('')}</div>
            ${res.per_candidate?.[c.candidate_id] ? `<div class="sub"><b style="color:var(--ink)">Edge:</b> ${esc(res.per_candidate[c.candidate_id].edge)}<br><b style="color:var(--ink)">Risk:</b> ${esc(res.per_candidate[c.candidate_id].risk)}</div>` : ''}
            <button class="btn sm" data-open="${c.candidate_id}">View full report</button>
          </div>`).join('')}</div>
        ${res.decision_tips?.length ? `<div><b>Suggested next steps</b><ul class="sub" style="margin:6px 0 0;padding-left:18px">${res.decision_tips.map(t => `<li>${esc(t)}</li>`).join('')}</ul></div>` : ''}
      </div>`, { wide: true });
      $$('[data-open]', $('#modal')).forEach(b => b.addEventListener('click', () => { closeModal(); openCandidateDetail(job.id, b.dataset.open, load); }));
    } catch (e) { toast(e.message, 'error'); }
  }

  // ---------------- gap pane
  async function gapPane() {
    paneEl.innerHTML = skeleton(3);
    try { gap = await api.skillGap(job.id); } catch (e) { paneEl.innerHTML = `<p class="sub">${esc(e.message)}</p>`; return; }
    if (!gap.pool_size) { paneEl.innerHTML = `<div class="card">${empty('rank', 'No screening data yet', 'Run AI screening to see how well your talent pool covers each requirement.')}</div>`; return; }
    paneEl.innerHTML = `<div class="grid g2" style="align-items:start">
      <div class="card card-pad"><div class="card-h"><h3>Requirement coverage across ${gap.pool_size} candidates</h3>
        <span class="sub row"><i class="chip ok" style="padding:0 6px">direct</i><i class="chip part" style="padding:0 6px">related</i></span></div>
        ${gap.skills.map(s => `<div class="gap-row"><div><b>${esc(s.skill)}</b><div class="sub" style="font-size:11px">${s.kind === 'must' ? 'Must-have' : 'Nice-to-have'}</div></div>
          <div class="stack" title="${s.full} direct · ${s.partial} related · ${s.missing} missing"><i class="f" style="width:${s.full / gap.pool_size * 100}%"></i><i class="p" style="width:${s.partial / gap.pool_size * 100}%"></i></div>
          <b class="num" style="text-align:right;color:var(--${s.coverage < 35 ? 'weak' : s.coverage < 65 ? 'partial' : 'strong'})">${s.coverage}%</b></div>`).join('')}
      </div>
      <div class="grid">
        <div class="insight">${icon('spark')}<span>${esc(gap.insight)}</span></div>
        <div class="card card-pad"><div class="card-h"><h3>Bonus skills in the pool</h3></div><p class="sub" style="margin-top:-6px">Skills candidates bring that the job doesn’t mention – worth considering as nice-to-haves.</p>
          <div class="chips">${gap.bonus_skills.map(b => `<span class="chip">${esc(b.skill)} <b class="num">${b.count}</b></span>`).join('') || '<span class="sub">–</span>'}</div></div>
      </div></div>`;
  }

  // ---------------- tabs / run
  async function setTab(t) {
    tab = t; $$('.tab', view).forEach(b => b.classList.toggle('active', b.dataset.t === t));
    if (t === 'ranking') { rankingShell(); paintList(); await _load(); } else gapPane();
  }
  $$('.tab', view).forEach(b => b.addEventListener('click', () => setTab(b.dataset.t)));

  async function pollRun(id) {
    const banner = $('#run-banner', view);
    const tick = async () => {
      try {
        const r = await api.run(id), pct = Math.round(((r.done + r.failed) / Math.max(r.total, 1)) * 100);
        banner.innerHTML = `<div class="card run-banner"><span class="spin" style="color:var(--brand)"></span><div style="flex:1"><div class="row spread"><b>${r.status === 'completed' ? 'Screening complete' : 'Agent screening in progress…'}</b><span class="num sub">${r.done + r.failed} / ${r.total}</span></div>
          <div class="progress" style="margin-top:8px"><i style="width:${pct}%"></i></div>
          <div class="sub" style="margin-top:6px">${esc(r.engine)}${r.blind ? ' · blind' : ''}${r.last ? ' · last: ' + esc(state.blind ? '…' : r.last) : ''}${r.failed ? ` · <b style="color:var(--weak)">${r.failed} failed</b>` : ''}${r.llm_error ? ' · LLM fallback active' : ''}</div></div></div>`;
        if (tab === 'ranking') _load();
        if (r.status === 'completed') {
          clearInterval(polling); polling = null;
          setTimeout(() => banner.innerHTML = '', 2500);
          toast(`Screened ${r.done} candidate${r.done === 1 ? '' : 's'}${r.failed ? `, ${r.failed} failed` : ''}`, r.failed ? 'error' : 'ok');
          if (tab === 'gap') gapPane();
        }
      } catch { clearInterval(polling); }
    };
    await tick(); polling = setInterval(tick, 1100);
  }

  $('#run', view).addEventListener('click', async e => {
    if (!pool) { toast('Upload some resumes first', 'error'); location.hash = '#/candidates'; return; }
    try {
      const unscreened = rows.length < pool;
      const r = await withBusy(e.currentTarget, () => api.runScreening({ job_id: job.id, blind: state.blind, force: !unscreened }));
      if (!r.run_id) { toast(r.message); return; }
      pollRun(r.run_id);
    } catch (er) { toast(er.message, 'error'); }
  });

  await setTab('ranking');
  poolInfo();
  if (!rows.length && pool) $('#list', view).innerHTML = empty('spark', `${pool} candidate${pool > 1 ? 's' : ''} ready to screen`, 'The agent will parse requirements, match skills, retrieve evidence from the vector DB, reason with Groq and score each candidate.', '<button class="btn primary" id="run2">Run AI screening</button>');
  $('#run2', view)?.addEventListener('click', () => $('#run', view).click());
  if (!pool) $('#list', view).innerHTML = empty('users', 'No candidates yet', 'Upload resumes (PDF, DOCX, TXT) or load the demo data to get started.', '<a class="btn primary" href="#/candidates">Add candidates</a>');
  return () => { clearInterval(polling); $('#cmp-bar')?.remove(); };
}
