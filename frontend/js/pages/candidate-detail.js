import { api } from '../api.js';
import { state } from '../state.js';
import { $, $$, esc, icon, ring, bar, recBadge, statusBadge, avatar, displayName, maskEmail, openDrawer, closeDrawer, toast, withBusy, scoreCls, COMP, STATUS, REC, fmtDate, redactIdentity } from '../ui.js';

const HOW = c => c >= 1 ? ['Direct', 'ok'] : c >= 0.9 ? ['Implied', 'ok'] : c >= 0.3 ? ['Related only', 'part'] : ['Missing', 'miss'];
const normW = () => { const w = state.weights, t = Object.values(w).reduce((a, b) => a + b, 0) || 1; return Object.fromEntries(Object.entries(w).map(([k, v]) => [k, v / t])); };

export async function openCandidateDetail(jobId, cid, onChange = () => {}) {
  openDrawer('<div class="dr-body"><div class="grid"><div class="skeleton" style="height:90px"></div><div class="skeleton" style="height:300px"></div></div></div>');
  let d;
  try { d = await api.detail(jobId, cid); } catch (e) { closeDrawer(); toast(e.message, 'error'); return; }
  const s = d.screening, c = d.candidate, a = s.assessment;
  let tab = 'overview', status = d.decision.status, kit = null, history = d.decision.history;
  const w = normW();
  const overall = Object.entries(s.components).reduce((t, [k, v]) => t + v * (w[k] || 0), 0);
  const final = s.knockout ? Math.min(overall, 55) : overall;
  const rec = s.knockout ? 'weak_match' : final >= 75 ? 'strong_match' : final >= 60 ? 'good_match' : final >= 45 ? 'partial_match' : 'weak_match';

  const header = () => `
    <div class="dr-head">
      <div class="row spread" style="align-items:flex-start">
        <div class="row" style="gap:16px">
          ${avatar(c.name, cid, 'lg')}
          <div>
            <h2 style="font-size:22px">${esc(displayName(c.name, cid))}</h2>
            <div class="sub">${esc(redactIdentity(c.headline || '', c))}</div>
            <div class="row wrap sub" style="gap:6px 14px;margin-top:6px">
              ${state.blind ? '<span class="chip brand">Blind review – identity hidden</span>' : `${c.email ? `<span>${esc(c.email)}</span>` : ''}${c.phone ? `<span>${esc(c.phone)}</span>` : ''}${c.location ? `<span>${esc(c.location)}</span>` : ''}`}
              <span>${c.total_years_experience ?? 0} yrs experience</span>
            </div>
          </div>
        </div>
        <button class="icon-btn" data-close aria-label="Close">${icon('x')}</button>
      </div>
      <div class="row spread wrap" style="margin:18px 0 6px;gap:14px">
        <div class="row" style="gap:16px">${ring(final, 78, 'overall')}
          <div style="display:grid;gap:6px"><div>${recBadge(rec, s.knockout)}</div>
            <div class="sub">Rank <b class="num" style="color:var(--ink)">#${d.rank ?? '–'}</b> of ${d.of} · top ${100 - (d.percentile ?? 0) || 1}%</div>
            <div class="sub" id="dec-badge">${statusBadge(status)}</div></div></div>
        <div class="chips" style="max-width:300px;justify-content:flex-end">
          <span class="chip ${a.source === 'llm' ? 'brand' : ''}" title="How the qualitative assessment was produced">${icon('spark')} ${a.source === 'llm' ? 'Groq LLM + LangGraph' : 'Rule-based'}</span>
          <span class="chip ${a.grounding >= .8 ? 'ok' : 'part'}" title="Share of AI-cited evidence quotes verified verbatim in the resume">${icon('check')} Grounding ${Math.round((a.grounding ?? 1) * 100)}%</span>
          ${s.blind ? '<span class="chip">Blind-screened</span>' : ''}
        </div>
      </div>
      <div class="tabs" role="tablist" style="margin:12px 0 0;border:0">${[['overview', 'Overview'], ['skills', 'Skills & evidence'], ['score', 'Score breakdown'], ['trace', 'Agent trace'], ['interview', 'Interview kit']]
        .map(([k, l]) => `<button class="tab ${tab === k ? 'active' : ''}" role="tab" data-tab="${k}">${l}</button>`).join('')}</div>
    </div>`;

  const overview = () => `
    <div class="sec"><div class="card card-pad" style="background:var(--brand-50);border-color:var(--brand-100)">
      <div class="sub" style="color:var(--brand-ink);font-weight:650;margin-bottom:4px">AI SUMMARY · confidence ${Math.round((a.confidence ?? .5) * 100)}%</div>
      <div style="font-size:15px;line-height:1.6">${esc(redactIdentity(a.summary || 'No summary available.', c))}</div></div></div>
    <div class="sec"><h4>${icon('check')} Strengths · with evidence from the resume</h4>
      ${a.strengths.length ? a.strengths.map(x => `<div class="ev-item"><b>${esc(redactIdentity(x.point, c))}</b>${x.evidence ? `<div class="quote">“${esc(redactIdentity(x.evidence, c))}” <span class="chip ok" style="margin-left:6px">${icon('check')} verified</span></div>` : '<div class="quote unv">No verifiable quote available</div>'}</div>`).join('') : '<p class="sub">None identified.</p>'}</div>
    <div class="sec"><h4>${icon('warn')} Gaps against the job</h4>
      ${a.gaps.length ? a.gaps.map(g => `<div class="ev-item row spread"><span>${esc(redactIdentity(g.point, c))}</span><span class="sev ${g.severity}">${esc(g.severity)}</span></div>`).join('') : '<p class="sub">No significant gaps.</p>'}</div>
    ${(a.red_flags.length || s.flags.length) ? `<div class="sec"><h4>${icon('shield')} Flags to verify</h4>${[...a.red_flags.map(r => ({ detail: r, severity: 'medium', type: 'AI' })), ...s.flags].map(f => `<div class="ev-item row spread"><span>${esc(redactIdentity(f.detail, c))}</span><span class="sev ${f.severity}">${esc(f.type.replace(/_/g, ' '))}</span></div>`).join('')}</div>` : ''}
    ${a.transferable_skills?.length ? `<div class="sec"><h4>Transferable skills</h4><div class="chips">${a.transferable_skills.map(t => `<span class="chip part">${esc(t)}</span>`).join('')}</div></div>` : ''}
    <div class="sec"><h4>Work history</h4>${s.experience.roles.map(r => `<div class="list-row"><div style="flex:1"><b>${esc(redactIdentity(r.title, c))}</b> <span class="sub">${esc(redactIdentity(r.company, c))}</span></div><span class="num sub">${r.years ?? 0}y</span>${r.relevant ? '<span class="chip ok">relevant</span>' : '<span class="chip">other</span>'}</div>`).join('') || '<p class="sub">No parsed roles.</p>'}</div>`;

  const skillsTab = () => {
    const rows = [...s.skills.matched.map(m => ({ ...m, credit: m.credit })), ...s.skills.missing_must.map(x => ({ skill: x, kind: 'must', credit: 0, evidence: '' })), ...s.skills.missing_nice.map(x => ({ skill: x, kind: 'nice', credit: 0, evidence: '' }))]
      .sort((a, b) => (a.kind === b.kind ? b.credit - a.credit : a.kind === 'must' ? -1 : 1));
    return `<div class="sec"><h4>Requirement coverage</h4><div class="card"><table class="table"><thead><tr><th>Skill</th><th>Type</th><th>Match</th><th>Evidence in resume</th></tr></thead><tbody>
      ${rows.map(r => { const [l, k] = HOW(r.credit); return `<tr><td><b>${esc(r.skill)}</b></td><td><span class="chip">${r.kind === 'must' ? 'Must-have' : 'Nice-to-have'}</span></td>
        <td><span class="chip ${k}">${l}</span>${r.via && r.credit < 1 && r.credit > 0 ? `<div class="sub" style="font-size:11px;margin-top:3px">${esc(r.via)}</div>` : ''}</td>
        <td class="sub" style="max-width:290px">${r.evidence ? `<span class="quote" style="display:block;margin:0">“${esc(redactIdentity(r.evidence, c))}”</span>` : '—'}</td></tr>`; }).join('')}
      </tbody></table></div></div>
      ${s.skills.extra_skills?.length ? `<div class="sec"><h4>Additional skills not requested</h4><div class="chips">${s.skills.extra_skills.map(x => `<span class="chip">${esc(x)}</span>`).join('')}</div></div>` : ''}`;
  };

  const scoreTab = () => `
    <div class="sec"><h4>How the ${final.toFixed(1)} was computed <span class="sub" style="text-transform:none;letter-spacing:0;font-weight:400">using your current weights</span></h4><div class="card card-pad">
      ${Object.entries(s.components).map(([k, v]) => `<div class="contrib"><div class="n">${COMP[k][0]}</div><div>${bar(v)}</div><div class="w num"><b style="color:var(--ink)">${v.toFixed(0)}</b> × ${(w[k] * 100).toFixed(0)}% = <b style="color:var(--ink)">${(v * w[k]).toFixed(1)}</b></div></div>`).join('')}
      <div class="row spread" style="border-top:1px solid var(--line);padding-top:12px;margin-top:6px"><b>Weighted total</b><b class="num">${overall.toFixed(1)}</b></div>
      ${s.knockout ? `<div class="insight" style="margin-top:12px">${icon('warn')}<span>Knock-out rule applied: fewer than 50% of must-have skills are covered, so the score is capped at 55.</span></div>` : ''}</div></div>
    <div class="grid g2">
      <div class="card card-pad"><h4 style="margin-bottom:8px">Experience</h4><div class="sub">Relevant: <b class="num" style="color:var(--ink)">${s.experience.relevant_years}y</b> · Total: <b class="num" style="color:var(--ink)">${s.experience.total_years}y</b> · Required: <b class="num" style="color:var(--ink)">${s.experience.required_years}y</b></div>${s.experience.notes.map(n => `<div class="sub" style="margin-top:6px">• ${esc(n)}</div>`).join('')}</div>
      <div class="card card-pad"><h4 style="margin-bottom:8px">Education</h4><div class="sub">Highest: <b style="color:var(--ink)">${esc(s.education.highest_level)}</b> · Required: <b style="color:var(--ink)">${esc(s.education.required_level)}</b></div>${s.education.certifications.map(x => `<div class="sub" style="margin-top:6px">🎓 ${esc(redactIdentity(x, c))}</div>`).join('')}</div>
    </div>
    <p class="sub" style="margin-top:14px">Semantic fit compares the job description to this resume in the vector database (${esc(s.semantic.backend)} embeddings, raw similarity ${s.semantic.avg_similarity}). AI quality is the LLM's holistic 0–100 judgement of depth, recency and impact.</p>`;

  const traceTab = () => `
    <div class="sec"><h4>LangGraph agent execution</h4><div class="tl">${s.agent_trace.map(t => `<div><code>${esc(t.step)}</code><small>${t.ms} ms</small><div class="sub">${esc(t.detail)}</div></div>`).join('')}</div></div>
    ${s.llm_error ? `<div class="insight">${icon('warn')}<span>LLM fallback: ${esc(s.llm_error)}</span></div>` : ''}
    <div class="sec"><h4>RAG: passages retrieved from the vector database</h4>${s.retrieved.map(r => `<div class="ev-item"><div class="row spread"><span class="chip">${esc(r.section)}</span><span class="num sub">similarity ${r.similarity}</span></div><div class="sub" style="margin-top:6px;color:var(--ink-2)">${esc(redactIdentity(r.text, c))}</div></div>`).join('') || '<p class="sub">Nothing retrieved.</p>'}</div>`;

  const kitBlock = (title, items) => items?.length ? `<div class="sec"><h4>${title}</h4>${items.map(q => `<div class="ev-item"><b>${esc(q.question)}</b><div class="sub" style="margin-top:4px">Why: ${esc(q.why)}</div><div class="sub">Look for: ${esc(q.look_for)}</div></div>`).join('')}</div>` : '';
  const interviewTab = () => kit ? `<div class="sub" style="margin-bottom:12px">Generated by ${kit.source === 'llm' ? 'Groq LLM' : 'rule-based templates'}</div>${kitBlock('Technical – verify claimed strengths', kit.technical)}${kitBlock('Probe the gaps', kit.gap_probes)}${kitBlock('Behavioural', kit.behavioral)}`
    : `<div class="empty"><div class="ill">${icon('chat')}</div><h3>Tailored interview kit</h3><p>Questions that verify this candidate's strengths and probe the gaps found during screening.</p><button class="btn primary" id="gen-kit" data-busy="Generating…">${icon('spark')} Generate kit</button></div>`;

  const foot = () => `
    <div class="dr-foot">
      <div class="row wrap" style="gap:8px">
        ${[['shortlisted', 'Shortlist', 'check'], ['interview', 'Interview', 'users'], ['on_hold', 'Hold', 'pause'], ['rejected', 'Reject', 'x']]
          .map(([k, l, i]) => `<button class="btn sm ${status === k ? 'primary' : ''}" data-dec="${k}">${icon(i)} ${l}</button>`).join('')}
        <input class="input" id="dec-note" placeholder="Reason / note (saved in the audit trail)" style="flex:1;min-width:180px;height:30px;padding:4px 10px">
      </div>
      ${history.length ? `<div class="note-log">${[...history].reverse().slice(0, 4).map(h => `<div>${fmtDate(h.at)} · <b>${esc(STATUS[h.status])}</b>${h.note ? ` – ${esc(redactIdentity(h.note, c))}` : ''}</div>`).join('')}</div>` : ''}
    </div>`;

  const paint = () => {
    const el = openDrawer(`${header()}<div class="dr-body" id="dr-body">${{ overview, skills: skillsTab, score: scoreTab, trace: traceTab, interview: interviewTab }[tab]()}</div>${foot()}`);
    $$('[data-tab]', el).forEach(b => b.addEventListener('click', () => { tab = b.dataset.tab; paint(); }));
    $$('[data-dec]', el).forEach(b => b.addEventListener('click', async () => {
      try {
        const note = $('#dec-note', el).value.trim();
        const r = await api.decide(jobId, cid, { status: b.dataset.dec, note });
        status = r.status; history = [...history, r]; toast(`${displayName(c.name, cid)} → ${STATUS[status]}`); onChange(); paint();
      } catch (e) { toast(e.message, 'error'); }
    }));
    $('#gen-kit', el)?.addEventListener('click', async e => { try { kit = await withBusy(e.currentTarget, () => api.interviewKit(jobId, cid)); paint(); } catch (er) { toast(er.message, 'error'); } });
    const body = $('#dr-body', el); if (body) body.scrollTop = 0;
  };
  paint();
}
