import { createContext, useContext, useEffect, useRef, useState } from 'react'
import { api } from '../api'

const GlossaryCtx = createContext({})
export function GlossaryProvider({ children }) {
  const [g, setG] = useState({})
  useEffect(() => { api('/glossary').then(setG).catch(() => {}) }, [])
  return <GlossaryCtx.Provider value={g}>{children}</GlossaryCtx.Provider>
}

/** Jargon with a plain-English tooltip (hover, focus or tap). */
export function Term({ k, children }) {
  const g = useContext(GlossaryCtx)
  const [open, setOpen] = useState(false)
  const ref = useRef(null)
  const text = g[k]
  useEffect(() => {
    if (!open) return
    const close = (e) => { if (ref.current && !ref.current.contains(e.target)) setOpen(false) }
    document.addEventListener('pointerdown', close)
    return () => document.removeEventListener('pointerdown', close)
  }, [open])
  if (!text) return <>{children ?? k}</>
  return (
    <span ref={ref} className="relative inline-block">
      <button type="button" className="cursor-help border-b border-dotted border-slate-400 text-left"
        onMouseEnter={() => setOpen(true)} onMouseLeave={() => setOpen(false)}
        onFocus={() => setOpen(true)} onBlur={() => setOpen(false)} onClick={() => setOpen((o) => !o)}
        aria-describedby={open ? `tip-${k}` : undefined}>
        {children ?? k}
      </button>
      {open && (
        <span id={`tip-${k}`} role="tooltip"
          className="absolute left-0 top-full z-50 mt-1 w-72 max-w-[80vw] rounded-lg bg-slate-900 p-3 text-xs font-normal normal-case leading-relaxed tracking-normal text-slate-100 shadow-xl dark:bg-slate-700">
          {text}
        </span>
      )}
    </span>
  )
}

const tones = {
  green: 'bg-emerald-100 text-emerald-800 dark:bg-emerald-900/50 dark:text-emerald-300',
  red: 'bg-red-100 text-red-800 dark:bg-red-900/50 dark:text-red-300',
  amber: 'bg-amber-100 text-amber-800 dark:bg-amber-900/50 dark:text-amber-300',
  blue: 'bg-sky-100 text-sky-800 dark:bg-sky-900/50 dark:text-sky-300',
  slate: 'bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300',
  purple: 'bg-violet-100 text-violet-800 dark:bg-violet-900/50 dark:text-violet-300',
}
export function Badge({ tone = 'slate', children }) {
  return <span className={`inline-flex items-center rounded-full px-2 py-0.5 text-xs font-semibold ${tones[tone]}`}>{children}</span>
}

export function statusTone(s) {
  return { ACCEPTED: 'green', REJECTED: 'red', USER_REJECTED: 'red', PENDING: 'slate', APPROVED: 'green', BLOCKED: 'slate', PAPER_CANDIDATE: 'amber' }[s] || 'slate'
}

export function Stat({ label, value, sub, tone }) {
  const color = tone === 'pos' ? 'text-emerald-600 dark:text-emerald-400' : tone === 'neg' ? 'text-red-600 dark:text-red-400' : ''
  return (
    <div className="card">
      <div className="label">{label}</div>
      <div className={`num text-2xl font-semibold ${color}`}>{value}</div>
      {sub && <div className="mt-1 text-xs text-slate-500 dark:text-slate-400">{sub}</div>}
    </div>
  )
}

export function Section({ title, right, children, className = '' }) {
  return (
    <section className={`card ${className}`}>
      {(title || right) && (
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-base font-semibold">{title}</h2>
          {right}
        </div>
      )}
      {children}
    </section>
  )
}

export function Empty({ children }) {
  return <div className="rounded-lg border border-dashed border-slate-300 p-6 text-center text-sm text-slate-500 dark:border-slate-700">{children}</div>
}

export function ErrorBox({ error }) {
  if (!error) return null
  return <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800 dark:border-red-900 dark:bg-red-950 dark:text-red-200">{error}</div>
}

export function Loading() {
  return <div className="p-6 text-sm text-slate-500">Loading…</div>
}

export function Bar({ value, max, danger = 0.8 }) {
  const pct = Math.max(0, Math.min(1, max ? value / max : 0))
  const color = pct >= 1 ? 'bg-red-600' : pct >= danger ? 'bg-amber-500' : 'bg-teal-600'
  return (
    <div className="h-2 w-full overflow-hidden rounded-full bg-slate-200 dark:bg-slate-800" role="meter" aria-valuenow={value} aria-valuemax={max}>
      <div className={`h-full ${color}`} style={{ width: `${pct * 100}%` }} />
    </div>
  )
}

export function Modal({ open, onClose, title, children }) {
  if (!open) return null
  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/50 p-4 sm:items-center" onClick={onClose}>
      <div className="card w-full max-w-lg" onClick={(e) => e.stopPropagation()} role="dialog" aria-modal="true" aria-label={title}>
        <h3 className="mb-3 text-lg font-semibold">{title}</h3>
        {children}
      </div>
    </div>
  )
}
