import { api } from '../api.js';
import { state } from '../state.js';
import { $, $$, esc, icon, avatar, displayName, maskEmail, empty, toast, withBusy, openModal, closeModal, openDrawer, closeDrawer, debounce, skeleton, fmtDate, redactIdentity } from '../ui.js';
import { refresh } from '../app.js';

export async function render(view) {
  let ai = false;
  view.innerHTML = `
    <div class="page-h"><div><h1 style="font-family:var(--serif);font-weight:400;font-size:34px">Candidates</h1><p>Resumes are parsed into structured profiles, skills are normalised against a taxonomy, and every profile is embedded into the vector database for semantic search.</p></div>
      <div class="row"><button class="btn" id="paste">${icon('file')} Paste profile</button></div></div>
    <div class="drop" id="drop" tabindex="0" role="button" aria-label="Upload resumes"><div class="ill">${icon('upload')}</div><b>Drop resumes here or click to browse</b><div class="sub">PDF, DOCX, TXT, MD · up to 50 files · identical resume text is skipped; names and emails may match</div><input type="file" id="file" multiple accept=".pdf,.docx,.txt,.md" hidden></div>
    <div id="upl" style="margin:12px 0"></div>
    <div class="card" style="margin-top:20px">
      <div class="row spread wrap" style="padding:14px 18px;border-bottom:1px solid var(--line);gap:12px">
        <div class="row" style="flex:1;min-width:260px"><input class="input" id="q" placeholder="Search by name, title or email…" style="max-width:420px"><label class="row sub" style="gap:6px;white-space:nowrap;cursor:pointer"><input type="checkbox" id="ai"> <span>${icon('spark')}</span> AI semantic search</label></div>
        <span class="sub" id="count"></span></div>
      <div id="list">${skeleton(3)}</div></div>`;

  const list = $('#list', view);
  const paint = (items, semantic) => {
    $('#count', view).textContent = `${items.length} candidate${items.length === 1 ? '' : 's'}`;
    if (!items.length) { list.innerHTML = empty('users', semantic ? 'No semantic matches' : 'No candidates yet', semantic ? 'Try describing the skills or experience differently.' : 'Upload resumes above, or load the demo data from the dashboard.', semantic ? '' : '<button class="btn primary" id="demo">Load demo data</button>'); $('#demo', view)?.addEventListener('click', seed); return; }
    list.innerHTML = `<table class="table"><thead><tr><th>Candidate</th><th class="hide-sm">Experience</th><th>Top skills</th>${semantic ? '<th>Best matching passage</th>' : '<th class="hide-sm">Parsed by</th>'}<th></th></tr></thead><tbody>
      ${items.map(c => `<tr class="click" data-id="${c.id}"><td>      <div class="row">${avatar(c.name, c.id)}<div><b>${esc(displayName(c.name, c.id))}</b><div class="sub" style="font-size:12px">${esc(redactIdentity(c.headline || '', { name: c.name }))}</div></div></div></td>
        <td class="hide-sm num">${c.years ?? 0} yrs</td><td><div class="chips">${c.skills.slice(0, 5).map(s => `<span class="chip">${esc(s)}</span>`).join('')}${c.skills.length > 5 ? `<span class="chip brand">+${c.skills.length - 5}</span>` : ''}</div></td>
        ${semantic ? `<td class="sub" style="max-width:320px"><span class="chip ok">${c.match.relevance}% relevant</span><div class="quote" style="margin-top:6px">${esc(c.match.text.slice(0, 160))}…</div></td>` : `<td class="hide-sm"><span class="chip ${c.parse_method === 'llm' ? 'brand' : ''}">${c.parse_method === 'llm' ? 'Groq LLM' : 'Rules'}</span></td>`}
        <td style="text-align:right"><button class="icon-btn" data-del="${c.id}" title="Delete" aria-label="Delete">${icon('trash')}</button></td></tr>`).join('')}</tbody></table>`;
    $$('tr.click', list).forEach(tr => tr.addEventListener('click', e => { if (!e.target.closest('[data-del]')) profile(tr.dataset.id); }));
    $$('[data-del]', list).forEach(b => b.addEventListener('click', async () => {
      if (!confirm('Delete this candidate and their screening results?')) return;
      try { await api.deleteCandidate(b.dataset.del); toast('Candidate deleted'); load(); } catch (e) { toast(e.message, 'error'); }
    }));
  };

  async function load() {
    const q = $('#q', view).value.trim();
    try {
      if (ai && q.length > 2) { const r = await api.semanticSearch(q, null); paint(r.results, true); }
      else paint((await api.candidates({ q, limit: 200 })).items, false);
    } catch (e) { list.innerHTML = `<p class="sub" style="padding:20px">${esc(e.message)}</p>`; }
  }
  const loadD = debounce(load, 300);
  $('#q', view).addEventListener('input', loadD);
  $('#ai', view).addEventListener('change', e => { ai = e.target.checked; $('#q', view).placeholder = ai ? 'Describe who you need, e.g. “built RAG pipelines with vector databases”' : 'Search by name, title or email…'; load(); });

  async function seed() { try { const r = await api.seedDemo(); toast(`Demo loaded: ${r.candidates_total} candidates`); refresh(); } catch (e) { toast(e.message, 'error'); } }

  async function profile(id) {
    openDrawer('<div class="dr-body">' + skeleton(4) + '</div>');
    try {
      const [c, sim] = await Promise.all([api.candidate(id), api.similar(id).catch(() => ({ similar: [] }))]);
      const p = c.profile;
      openDrawer(`<div class="dr-head"><div class="row spread" style="align-items:flex-start;padding-bottom:16px">      <div class="row" style="gap:16px">${avatar(c.name, id, 'lg')}<div><h2 style="font-size:22px">${esc(displayName(c.name, id))}</h2><div class="sub">${esc(redactIdentity(c.headline || '', p))}</div>
        <div class="sub" style="margin-top:4px">${state.blind ? 'Identity hidden' : [c.email, c.phone, c.location].filter(Boolean).map(esc).join(' · ')}</div></div></div><button class="icon-btn" data-close aria-label="Close">${icon('x')}</button></div></div>
        <div class="dr-body">
          <div class="sec"><h4>Summary</h4><p style="margin:0">${esc(redactIdentity(p.summary || '—', p))}</p></div>
          <div class="sec"><h4>Skills (${p.skills.length})</h4><div class="chips">${p.skills.map(s => `<span class="chip brand">${esc(s)}</span>`).join('')}</div></div>
          <div class="sec"><h4>Experience · ${p.total_years_experience} yrs total</h4>${p.experience.map(e => `<div class="ev-item"><div class="row spread"><b>${esc(redactIdentity(e.title, p))}</b><span class="sub num">${esc(e.start)} – ${esc(e.end)} ${e.years ? `· ${e.years}y` : ''}</span></div><div class="sub">${esc(redactIdentity(e.company, p))}</div>${e.description ? `<div style="margin-top:6px;font-size:13px;color:var(--ink-2)">${esc(redactIdentity(e.description, p))}</div>` : ''}</div>`).join('') || '<p class="sub">No roles parsed.</p>'}</div>
          <div class="sec"><h4>Education</h4>${p.education.map(e => `<div class="ev-item">${esc(redactIdentity(e.degree, p))} ${e.institution ? '· ' + esc(redactIdentity(e.institution, p)) : ''} <span class="chip">${esc(e.level || '—')}</span> ${esc(e.year || '')}</div>`).join('') || '<p class="sub">—</p>'}</div>
          ${sim.similar.length ? `<div class="sec"><h4>${icon('spark')} Similar candidates (vector similarity)</h4>${sim.similar.slice(0, 4).map(s => `<div class="list-row">${avatar(s.name, s.id)}<div style="flex:1"><b>${esc(displayName(s.name, s.id))}</b><div class="sub" style="font-size:12px">shared: ${s.shared_skills.slice(0, 4).map(esc).join(', ') || '—'}</div></div><span class="chip brand">${s.similarity}%</span></div>`).join('')}</div>` : ''}
          ${state.blind ? '<div class="sec"><span class="chip brand">Original resume text hidden during blind review</span></div>' : `<details><summary class="sub" style="cursor:pointer">Original resume text · ${esc(c.filename || '')}</summary><pre style="white-space:pre-wrap;font:12.5px/1.6 var(--font);background:var(--surface);border:1px solid var(--line);border-radius:12px;padding:14px;margin-top:10px">${esc(c.raw_text)}</pre></details>`}
        </div>`);
    } catch (e) { closeDrawer(); toast(e.message, 'error'); }
  }

  // upload
  const drop = $('#drop', view), file = $('#file', view);
  async function upload(files) {
    files = [...files]; if (!files.length) return;
    const box = $('#upl', view);
    box.innerHTML = `<div class="card card-pad row"><span class="spin" style="color:var(--brand)"></span><div><b>Parsing ${files.length} file${files.length > 1 ? 's' : ''}…</b><div class="sub">Extracting text, structuring the profile and indexing in the vector database.</div></div></div>`;
    try {
      const r = await api.upload(files, state.blind);
      box.innerHTML = `<div class="card card-pad"><b>${r.created} added${r.duplicates ? ` · ${r.duplicates} duplicate${r.duplicates > 1 ? 's' : ''} skipped` : ''}${r.failed ? ` · ${r.failed} failed` : ''}</b>
        ${r.results.filter(x => x.status !== 'created').map(x => `<div class="upl-item"><span class="chip ${x.status === 'failed' ? 'miss' : 'part'}">${x.status}</span>${esc(x.filename)} <span class="sub">${esc(x.error || 'same resume text is already in the pool')}</span></div>`).join('')}</div>`;
      if (r.created) toast(`${r.created} candidate${r.created > 1 ? 's' : ''} added`);
      load();
    } catch (e) { box.innerHTML = ''; toast(e.message, 'error'); }
  }
  drop.addEventListener('click', () => file.click());
  drop.addEventListener('keydown', e => (e.key === 'Enter' || e.key === ' ') && file.click());
  file.addEventListener('change', () => { upload(file.files); file.value = ''; });
  ['dragenter', 'dragover'].forEach(ev => drop.addEventListener(ev, e => { e.preventDefault(); drop.classList.add('over'); }));
  ['dragleave', 'drop'].forEach(ev => drop.addEventListener(ev, e => { e.preventDefault(); drop.classList.remove('over'); }));
  drop.addEventListener('drop', e => upload(e.dataTransfer.files));

  $('#paste', view).addEventListener('click', () => {
    const m = openModal(`<div class="modal-h"><h3 style="font-size:18px">Paste a resume or profile</h3><button class="icon-btn" data-close>${icon('x')}</button></div>
      <div class="modal-b"><label class="f">Profile text<textarea class="textarea" id="ptext" style="min-height:260px" placeholder="Paste a resume, LinkedIn profile text, or portfolio summary…"></textarea></label></div>
      <div class="modal-f"><button class="btn" data-close>Cancel</button><button class="btn primary" id="padd" data-busy="Parsing…">Add candidate</button></div>`);
    $('#padd', m).addEventListener('click', async e => {
      try { const r = await withBusy(e.currentTarget, () => api.addText($('#ptext', m).value, undefined, state.blind)); closeModal(); toast(r.status === 'duplicate' ? 'Same resume text is already in the pool' : 'Candidate added'); load(); } catch (er) { toast(er.message, 'error'); }
    });
  });
  await load();
}
