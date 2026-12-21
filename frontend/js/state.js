const ls = {
  get(k, d) { try { const v = localStorage.getItem('tl.' + k); return v === null ? d : JSON.parse(v); } catch { return d; } },
  set(k, v) { try { localStorage.setItem('tl.' + k, JSON.stringify(v)); } catch {} },
};

export const DEFAULT_WEIGHTS = { skills: 40, experience: 20, semantic: 15, education: 10, quality: 15 };
const savedWeights = ls.get('weights', { ...DEFAULT_WEIGHTS });
const savedWeightTotal = Object.values(savedWeights).reduce((sum, value) => sum + Number(value || 0), 0);
const initialWeights = savedWeightTotal <= 0
  ? { ...DEFAULT_WEIGHTS }
  : savedWeightTotal <= 5
    ? Object.fromEntries(Object.entries(savedWeights).map(([key, value]) => [key, value * 100]))
    : savedWeights;

export const state = {
  jobs: [],
  jobId: ls.get('jobId', null),
  blind: ls.get('blind', false),
  weights: initialWeights,
  sysStatus: null,
  _subs: new Set(),
  get job() { return this.jobs.find(j => j.id === this.jobId) || null; },
  set(patch) {
    Object.assign(this, patch);
    if ('jobId' in patch) ls.set('jobId', this.jobId);
    if ('blind' in patch) ls.set('blind', this.blind);
    if ('weights' in patch) ls.set('weights', this.weights);
    this._subs.forEach(fn => fn(patch));
  },
  subscribe(fn) { this._subs.add(fn); return () => this._subs.delete(fn); },
};
export { ls };
