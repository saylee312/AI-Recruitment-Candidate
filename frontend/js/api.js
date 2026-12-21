const API_ORIGIN = window.location.port === '5500'
  ? `${window.location.protocol}//${window.location.hostname}:8000`
  : '';
const BASE = `${API_ORIGIN}/api/v1`;

async function request(path, { method = 'GET', body, form } = {}) {
  const opts = { method, headers: {} };
  if (form) opts.body = form;
  else if (body !== undefined) { opts.body = JSON.stringify(body); opts.headers['Content-Type'] = 'application/json'; }
  let res;
  try { res = await fetch(BASE + path, opts); }
  catch { throw new Error('Cannot reach the API. Is the backend running?'); }
  if (!res.ok) {
    let msg = res.statusText;
    try { const j = await res.json(); msg = typeof j.detail === 'string' ? j.detail : JSON.stringify(j.detail ?? j); } catch {}
    throw new Error(msg);
  }
  return res.status === 204 ? null : res.json();
}

const qs = (o = {}) => {
  const p = new URLSearchParams(Object.entries(o).filter(([, v]) => v !== undefined && v !== null && v !== ''));
  const s = p.toString(); return s ? '?' + s : '';
};

export const api = {
  status: () => request('/system/status'),
  llmPing: () => request('/system/llm-ping', { method: 'POST' }),
  seedDemo: () => request('/system/seed-demo', { method: 'POST' }),

  jobs: () => request('/jobs'),
  job: id => request(`/jobs/${id}`),
  analyzeJob: (description, title) => request('/jobs/analyze', { method: 'POST', body: { description, title } }),
  createJob: b => request('/jobs', { method: 'POST', body: b }),
  updateJob: (id, b) => request(`/jobs/${id}`, { method: 'PUT', body: b }),
  deleteJob: id => request(`/jobs/${id}`, { method: 'DELETE' }),

  candidates: (p) => request('/candidates' + qs(p)),
  candidate: id => request(`/candidates/${id}`),
  upload: (files, blind = false) => { const f = new FormData(); files.forEach(x => f.append('files', x)); f.append('blind', blind); return request('/candidates/upload', { method: 'POST', form: f }); },
  addText: (text, filename, blind = false) => request('/candidates/text', { method: 'POST', body: { text, filename, blind } }),
  semanticSearch: (q, job_id) => request('/candidates/search/semantic' + qs({ q, job_id })),
  similar: id => request(`/candidates/${id}/similar`),
  deleteCandidate: id => request(`/candidates/${id}`, { method: 'DELETE' }),

  runScreening: b => request('/screening/run', { method: 'POST', body: b }),
  run: id => request(`/screening/runs/${id}`),
  rerank: (jobId, b) => request(`/screening/jobs/${jobId}/rerank`, { method: 'POST', body: b }),
  skillGap: jobId => request(`/screening/jobs/${jobId}/skill-gap`),
  detail: (jobId, cid) => request(`/screening/jobs/${jobId}/candidates/${cid}`),
  interviewKit: (jobId, cid) => request(`/screening/jobs/${jobId}/candidates/${cid}/interview-kit`, { method: 'POST' }),
  compare: b => request('/screening/compare', { method: 'POST', body: b }),

  decide: (jobId, cid, b) => request(`/shortlist/${jobId}/${cid}/decision`, { method: 'PUT', body: b }),
  note: (jobId, cid, note) => request(`/shortlist/${jobId}/${cid}/notes`, { method: 'POST', body: { note } }),
  board: jobId => request(`/shortlist/${jobId}/board`),
  audit: jobId => request(`/shortlist/${jobId}/audit`),
  exportUrl: (jobId, only, blind = false) => `${BASE}/shortlist/${jobId}/export.csv?only_shortlisted=${only}&blind=${blind}`,

  ask: b => request('/copilot/ask', { method: 'POST', body: b }),
  overview: jobId => request('/analytics/overview' + qs({ job_id: jobId })),
};
