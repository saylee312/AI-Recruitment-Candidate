import { state } from './state.js';

export const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
export function redactIdentity(text, profile = {}) {
  let safe = String(text ?? '');
  if (!state.blind) return safe;
  safe = safe.replace(/[\w.+-]+@[\w-]+\.[\w.-]+/g, '[email]')
    .replace(/(?<!\w)\+?(?:\d[\s().-]*){8,14}\d(?!\w)/g, '[phone]')
    .replace(/(?:https?:\/\/|www\.)\S+|(?:linkedin|github)\.com\/\S+/gi, '[link]');
  for (const part of [profile.name || '', ...(profile.name || '').split(/\s+/)]) {
    if (part.length > 2) safe = safe.replace(new RegExp(part.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'gi'), '[name]');
  }
  return safe;
}
export const $ = (sel, el = document) => el.querySelector(sel);
export const $$ = (sel, el = document) => [...el.querySelectorAll(sel)];
export const icon = (n, cls = '') => `<svg class="${cls}"><use href="#i-${n}"/></svg>`;
export const debounce = (fn, ms = 200) => { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; };

export const REC = {
  strong_match: { label: 'Strong match', cls: 'strong' }, good_match: { label: 'Good match', cls: 'good' },
  partial_match: { label: 'Partial match', cls: 'partial' }, weak_match: { label: 'Weak match', cls: 'weak' },
};
export const STATUS = { pending: 'Pending', shortlisted: 'Shortlisted', interview: 'Interview', on_hold: 'On hold', rejected: 'Rejected' };
export const COMP = {
  skills: ['Skills', 'S'], experience: ['Experience', 'E'], semantic: ['Semantic fit', 'M'], education: ['Education', 'Ed'], quality: ['AI quality', 'Q'],
};
export const scoreCls = s => s >= 75 ? 'strong' : s >= 60 ? 'good' : s >= 45 ? 'partial' : 'weak';

const hue = s => { let h = 0; for (const c of String(s)) h = (h * 31 + c.charCodeAt(0)) % 360; return h; };
export const displayName = (name, id) => state.blind ? `Candidate ${String(id || name).replace(/[^a-z0-9]/gi, '').slice(0, 4).toUpperCase()}` : (name || 'Unknown');
export const maskEmail = e => state.blind ? '' : e;
export function avatar(name, id, cls = '') {
  if (state.blind) return `<span class="avatar ${cls}" style="background:#64748b">${icon('shield')}</span>`;
  const ini = (name || '?').split(/\s+/).map(w => w[0]).slice(0, 2).join('').toUpperCase();
  const h = hue(name);
  return `<span class="avatar ${cls}" style="background:linear-gradient(135deg,hsl(${h} 55% 46%),hsl(${(h + 40) % 360} 60% 38%))">${esc(ini)}</span>`;
}

export function ring(score, size = 64, label = '') {
  const s = Math.max(0, Math.min(100, Number(score) || 0)), r = 15.9, c = 2 * Math.PI * r;
  const col = { strong: 'var(--strong)', good: 'var(--good)', partial: 'var(--partial)', weak: 'var(--weak)' }[scoreCls(s)];
  return `<div class="ring" style="width:${size}px;height:${size}px" title="${s.toFixed(1)} / 100">
    <svg viewBox="0 0 36 36"><circle class="trk" cx="18" cy="18" r="${r}" stroke-width="3.4"/>
    <circle class="val" cx="18" cy="18" r="${r}" stroke-width="3.4" stroke="${col}" stroke-dasharray="${c}" stroke-dashoffset="${c * (1 - s / 100)}"/></svg>
    <b class="num" style="font-size:${size * .31}px;color:${col}">${Math.round(s)}</b>${label ? `<small>${label}</small>` : ''}</div>`;
}
export const recBadge = (rec, knock) => `<span class="badge ${rec}" title="${knock ? 'Capped: fewer than 50% of must-have skills covered' : ''}">${REC[rec]?.label || rec}${knock ? ' ·&nbsp;capped' : ''}</span>`;
export const statusBadge = s => `<span class="badge ${s}">${STATUS[s] || s}</span>`;
export const bar = (v, cls) => `<div class="bar ${cls ?? scoreCls(v)}"><i style="width:${Math.max(2, Math.min(100, v))}%"></i></div>`;

export const empty = (ic, title, text, action = '') =>
  `<div class="empty"><div class="ill">${icon(ic)}</div><h3>${esc(title)}</h3><p>${esc(text)}</p>${action}</div>`;
export const skeleton = (n = 4) => `<div class="grid">${Array.from({ length: n }, () => '<div class="skeleton" style="height:64px"></div>').join('')}</div>`;

// ---------- toasts / overlays
export function toast(msg, type = 'ok') {
  const el = document.createElement('div');
  el.className = `toast ${type === 'error' ? 'err' : 'ok'}`;
  el.innerHTML = `${icon(type === 'error' ? 'warn' : 'check')}<span>${esc(msg)}</span>`;
  $('#toasts').append(el);
  setTimeout(() => { el.style.opacity = 0; el.style.transition = '.3s'; setTimeout(() => el.remove(), 300); }, type === 'error' ? 6000 : 3200);
}

let drawerClose = null;
export function openDrawer(html, onClose) {
  const d = $('#drawer'); d.innerHTML = html; d.classList.add('on'); d.setAttribute('aria-hidden', 'false');
  $('#scrim').classList.add('on'); drawerClose = onClose || null;
  d.querySelector('[data-close]')?.addEventListener('click', closeDrawer);
  return d;
}
export function closeDrawer() {
  $('#drawer').classList.remove('on'); $('#drawer').setAttribute('aria-hidden', 'true');
  if (!$('#modal').classList.contains('on')) $('#scrim').classList.remove('on');
  drawerClose?.(); drawerClose = null;
}
export function openModal(html, { wide = false } = {}) {
  const m = $('#modal'); m.innerHTML = `<div class="modal ${wide ? 'wide' : ''}" role="dialog" aria-modal="true">${html}</div>`;
  m.classList.add('on'); m.setAttribute('aria-hidden', 'false');
  m.querySelectorAll('[data-close]').forEach(b => b.addEventListener('click', closeModal));
  return m.firstElementChild;
}
export function closeModal() { const m = $('#modal'); m.classList.remove('on'); m.innerHTML = ''; m.setAttribute('aria-hidden', 'true'); }
document.addEventListener('keydown', e => { if (e.key === 'Escape') { if ($('#modal').classList.contains('on')) closeModal(); else closeDrawer(); } });
document.addEventListener('click', e => { if (e.target.id === 'scrim') closeDrawer(); if (e.target.id === 'modal') closeModal(); });

export async function withBusy(btn, fn) {
  const html = btn.innerHTML; btn.disabled = true; btn.innerHTML = `<span class="spin"></span> ${btn.dataset.busy || 'Working…'}`;
  try { return await fn(); } finally { btn.disabled = false; btn.innerHTML = html; }
}

// ---------- tag input (skills editor)
export function tagInput(container, initial = [], kind = 'brand') {
  let tags = [...initial];
  const paint = () => {
    container.innerHTML = tags.map((t, i) => `<span class="chip ${kind}">${esc(t)}<button type="button" data-i="${i}" aria-label="Remove">${icon('x')}</button></span>`).join('') +
      `<input placeholder="${tags.length ? '' : 'Type a skill and press Enter'}" aria-label="Add skill">`;
    const inp = container.querySelector('input');
    inp.addEventListener('keydown', e => {
      if ((e.key === 'Enter' || e.key === ',') && inp.value.trim()) { e.preventDefault(); add(inp.value); }
      else if (e.key === 'Backspace' && !inp.value && tags.length) { tags.pop(); paint(); container.querySelector('input').focus(); }
    });
    inp.addEventListener('blur', () => inp.value.trim() && add(inp.value));
    container.querySelectorAll('button').forEach(b => b.addEventListener('click', () => { tags.splice(+b.dataset.i, 1); paint(); }));
  };
  const add = v => { v.split(',').map(x => x.trim().toLowerCase()).filter(Boolean).forEach(x => !tags.includes(x) && tags.push(x)); paint(); container.querySelector('input').focus(); };
  container.addEventListener('click', e => e.target === container && container.querySelector('input').focus());
  paint();
  return { get: () => tags, set: v => { tags = [...v]; paint(); } };
}

export const fmtDate = iso => { try { return new Date(iso).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' }); } catch { return iso || ''; } };
export const ago = iso => { const s = (Date.now() - new Date(iso)) / 1000; return s < 60 ? 'just now' : s < 3600 ? `${Math.floor(s / 60)}m ago` : s < 86400 ? `${Math.floor(s / 3600)}h ago` : `${Math.floor(s / 86400)}d ago`; };
