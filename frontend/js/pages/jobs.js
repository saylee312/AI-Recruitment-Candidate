import { api } from '../api.js';
import { state } from '../state.js';
import { $, $$, esc, icon, empty, toast, withBusy, openModal, closeModal, tagInput } from '../ui.js';
import { loadJobs, refresh } from '../app.js';

const EDU = [['none', 'No requirement'], ['highschool', 'High school'], ['diploma', 'Diploma'], ['bachelor', "Bachelor's"], ['master', "Master's"], ['phd', 'PhD']];

export async function render(view) {
  await loadJobs();
  const jobs = state.jobs;
  view.innerHTML = `
    <div class="page-h"><div><h1 style="font-family:var(--serif);font-weight:400;font-size:34px">Jobs</h1><p>Define what “good” looks like. Paste a job description and let AI turn it into structured, editable requirements.</p></div>
      <button class="btn primary" id="new">${icon('plus')} New job</button></div>
    ${jobs.length ? `<div class="grid g2">${jobs.map(j => `
      <article class="card job-card">
        <div class="row spread" style="align-items:flex-start"><div><h3>${esc(j.title)}</h3><div class="meta"><span>${esc(j.company || '—')}</span>${j.location ? `<span>${esc(j.location)}</span>` : ''}<span>${esc(j.employment_type)}</span>${j.seniority ? `<span style="text-transform:capitalize">${esc(j.seniority)}</span>` : ''}</div></div>
          <div class="row"><button class="icon-btn" data-edit="${j.id}" title="Edit">${icon('file')}</button><button class="icon-btn" data-del="${j.id}" title="Delete">${icon('trash')}</button></div></div>
        <div><div class="sub" style="margin-bottom:6px;font-weight:600">MUST HAVE</div><div class="chips">${j.must_have_skills.map(s => `<span class="chip brand">${esc(s)}</span>`).join('') || '<span class="sub">none</span>'}</div></div>
        ${j.nice_to_have_skills.length ? `<div><div class="sub" style="margin-bottom:6px;font-weight:600">NICE TO HAVE</div><div class="chips">${j.nice_to_have_skills.map(s => `<span class="chip">${esc(s)}</span>`).join('')}</div></div>` : ''}
        <div class="stat-row"><div><b class="num">${j.min_years_experience}+</b><span>years exp.</span></div><div><b class="num">${j.screened}</b><span>screened</span></div><div><b class="num">${j.shortlisted}</b><span>shortlisted</span></div>
          <div style="margin-left:auto;align-self:center"><button class="btn sm primary" data-open="${j.id}">${icon('rank')} Screen</button></div></div>
      </article>`).join('')}</div>`
      : `<div class="card">${empty('job', 'No jobs yet', 'Create your first job to start screening candidates.', `<button class="btn primary" id="new2">${icon('plus')} Create job</button>`)}</div>`}`;

  const open = (job) => {
    const j = job || { title: '', company: '', location: '', employment_type: 'Full-time', seniority: '', description: '', responsibilities: [], must_have_skills: [], nice_to_have_skills: [], min_years_experience: 0, education_level: 'none' };
    const m = openModal(`
      <div class="modal-h"><h3 style="font-size:18px">${job ? 'Edit job' : 'New job'}</h3><button class="icon-btn" data-close aria-label="Close">${icon('x')}</button></div>
      <form id="job-form"><div class="modal-b">
        <label class="f">Job description <small>Paste the full posting – then let AI extract the requirements.</small><textarea class="textarea" name="description" style="min-height:170px" required minlength="20">${esc(j.description)}</textarea></label>
        <div class="row"><button type="button" class="btn" id="analyze" data-busy="Analysing…">${icon('spark')} Extract requirements with AI</button><span class="sub" id="an-note"></span></div>
        <div class="grid g2"><label class="f">Job title<input class="input" name="title" value="${esc(j.title)}" required></label><label class="f">Company<input class="input" name="company" value="${esc(j.company)}"></label>
          <label class="f">Location<input class="input" name="location" value="${esc(j.location)}"></label>
          <label class="f">Seniority<select class="select" name="seniority">${['', 'intern', 'junior', 'mid', 'senior', 'lead', 'principal'].map(s => `<option value="${s}" ${s === j.seniority ? 'selected' : ''}>${s || '—'}</option>`).join('')}</select></label>
          <label class="f">Minimum years of experience<input class="input" type="number" min="0" max="40" step="0.5" name="min_years_experience" value="${j.min_years_experience}"></label>
          <label class="f">Education<select class="select" name="education_level">${EDU.map(([v, l]) => `<option value="${v}" ${v === j.education_level ? 'selected' : ''}>${l}</option>`).join('')}</select></label></div>
        <label class="f">Must-have skills <small>Hard requirements – weighted 3× and subject to the knock-out rule.</small><div class="tag-input" id="t-must"></div></label>
        <label class="f">Nice-to-have skills<div class="tag-input" id="t-nice"></div></label>
        <label class="f">Key responsibilities <small>One per line – used for semantic matching.</small><textarea class="textarea" name="responsibilities" style="min-height:90px">${esc(j.responsibilities.join('\n'))}</textarea></label>
      </div><div class="modal-f"><button type="button" class="btn" data-close>Cancel</button><button class="btn primary" type="submit" data-busy="Saving…">${job ? 'Save changes' : 'Create job'}</button></div></form>`, { wide: false });
    const must = tagInput($('#t-must', m), j.must_have_skills, 'brand'), nice = tagInput($('#t-nice', m), j.nice_to_have_skills, '');
    const f = $('#job-form', m);
    $('#analyze', m).addEventListener('click', async e => {
      const desc = f.description.value;
      if (desc.length < 40) return toast('Paste a longer job description first', 'error');
      try {
        const { requirements: r, method } = await withBusy(e.currentTarget, () => api.analyzeJob(desc, f.title.value));
        if (!f.title.value) f.title.value = r.title || '';
        f.location.value ||= r.location || ''; f.seniority.value = r.seniority || ''; f.min_years_experience.value = r.min_years_experience;
        f.education_level.value = r.education_level; f.responsibilities.value = (r.responsibilities || []).join('\n');
        must.set(r.must_have_skills); nice.set(r.nice_to_have_skills);
        $('#an-note', m).textContent = method === 'llm' ? 'Extracted by Groq – review and edit below.' : 'Extracted with rules (add GROQ_API_KEY for AI extraction) – review below.';
      } catch (er) { toast(er.message, 'error'); }
    });
    f.addEventListener('submit', async e => {
      e.preventDefault();
      const body = { title: f.title.value.trim(), company: f.company.value.trim(), location: f.location.value.trim(), seniority: f.seniority.value, employment_type: j.employment_type,
        description: f.description.value, min_years_experience: +f.min_years_experience.value || 0, education_level: f.education_level.value,
        must_have_skills: must.get(), nice_to_have_skills: nice.get(), responsibilities: f.responsibilities.value.split('\n').map(x => x.trim()).filter(Boolean) };
      try {
        const saved = await withBusy($('[type=submit]', f), () => job ? api.updateJob(job.id, body) : api.createJob(body));
        closeModal(); toast(job ? 'Job updated' : 'Job created');
        if (!job) state.set({ jobId: saved.id });
        await refresh(); await loadJobs();
      } catch (er) { toast(er.message, 'error'); }
    });
  };

  $('#new', view).addEventListener('click', () => open());
  $('#new2', view)?.addEventListener('click', () => open());
  $$('[data-edit]', view).forEach(b => b.addEventListener('click', () => open(jobs.find(j => j.id === b.dataset.edit))));
  $$('[data-open]', view).forEach(b => b.addEventListener('click', () => { state.set({ jobId: b.dataset.open }); location.hash = '#/screening'; }));
  $$('[data-del]', view).forEach(b => b.addEventListener('click', async () => {
    const j = jobs.find(x => x.id === b.dataset.del);
    if (!confirm(`Delete “${j.title}” and all its screening results?`)) return;
    try { await api.deleteJob(j.id); if (state.jobId === j.id) state.set({ jobId: null }); toast('Job deleted'); await loadJobs(); refresh(); } catch (e) { toast(e.message, 'error'); }
  }));
}
