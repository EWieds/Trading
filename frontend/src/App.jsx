import { useState } from 'react'
import { NavLink, Route, Routes, useLocation, useNavigate } from 'react-router-dom'
import { api, useApi } from './api'
import { Badge, GlossaryProvider, Modal, Term } from './components/ui'
import Dashboard from './pages/Dashboard'
import Signals from './pages/Signals'
import StrategyLab from './pages/StrategyLab'
import Journal from './pages/Journal'
import Drift from './pages/Drift'
import Settings from './pages/Settings'
import Onboarding from './pages/Onboarding'
import Confidence from './pages/Confidence'

const NAV = [
  ['/', 'Dashboard'], ['/signals', 'Signals'], ['/lab', 'Strategy Lab'], ['/confidence', 'Confidence'],
  ['/journal', 'Journal'], ['/drift', 'Paper vs Backtest'], ['/settings', 'Settings'],
]

function ModeBanner({ st, onKill }) {
  if (!st) return <div className="h-12 bg-slate-800" />
  const live = st.mode === 'LIVE_RESTRICTED'
  const color = st.kill_switch ? 'bg-red-700' : live ? 'bg-red-600' : st.demo ? 'bg-violet-700' : st.mode === 'PAPER' ? 'bg-amber-600' : 'bg-sky-700'
  const label = { ALERTS_ONLY: 'Alerts only: no orders are placed', PAPER: 'Paper trading: simulated money', LIVE_RESTRICTED: 'LIVE trading: REAL MONEY (restricted)' }[st.mode]
  return (
    <div className={`sticky top-0 z-40 ${color} text-white shadow`}>
      <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-x-3 gap-y-1 px-4 py-2 text-sm">
        <span className="font-bold tracking-wide">SwingDesk</span>
        {st.demo && <span className="rounded bg-white/20 px-2 py-0.5 text-xs font-bold">DEMO · synthetic data</span>}
        <span className="font-semibold"><Term k={st.mode}>{st.mode.replace('_', ' ')}</Term></span>
        <span className="hidden opacity-90 sm:inline">— {label}</span>
        {st.kill_switch && <span className="rounded bg-white px-2 py-0.5 text-xs font-bold text-red-700">KILL SWITCH ON</span>}
        {st.halt && <span className="rounded bg-white/90 px-2 py-0.5 text-xs font-bold text-red-700">HALTED: {st.halt.reason?.split(':')[0]}</span>}
        {!st.broker_ok && <span className="rounded bg-white/20 px-2 py-0.5 text-xs">broker unreachable</span>}
        <div className="ml-auto">
          <button onClick={onKill} className={`btn ${st.kill_switch ? 'bg-white text-red-700 hover:bg-red-50' : 'bg-red-600 text-white ring-2 ring-white/70 hover:bg-red-700'} py-1.5 font-bold`}>
            {st.kill_switch ? 'Release kill switch' : '■ KILL SWITCH'}
          </button>
        </div>
      </div>
    </div>
  )
}

export default function App() {
  const status = useApi('/status', { interval: 15000 })
  const onb = useApi('/onboarding')
  const [killOpen, setKillOpen] = useState(false)
  const [flatten, setFlatten] = useState(false)
  const [busy, setBusy] = useState(false)
  const nav = useNavigate()
  const location = useLocation()
  const st = status.data

  async function toggleKill() {
    setBusy(true)
    try {
      await api('/killswitch', { method: 'POST', body: { engage: !st.kill_switch, flatten } })
      await status.reload()
      setKillOpen(false)
    } finally { setBusy(false) }
  }

  const needsOnboarding = onb.data && !onb.data.done
  return (
    <GlossaryProvider>
      <ModeBanner st={st} onKill={() => setKillOpen(true)} />
      <div className="mx-auto flex max-w-7xl flex-col gap-4 px-4 py-4 md:flex-row">
        <nav className="-mx-4 flex gap-1 overflow-x-auto px-4 md:mx-0 md:w-48 md:shrink-0 md:flex-col md:overflow-visible md:px-0" aria-label="Main">
          {NAV.map(([to, label]) => (
            <NavLink key={to} to={to} end={to === '/'}
              className={({ isActive }) => `whitespace-nowrap rounded-lg px-3 py-2 text-sm font-medium ${isActive ? 'bg-teal-700 text-white' : 'text-slate-600 hover:bg-slate-200 dark:text-slate-300 dark:hover:bg-slate-800'}`}>
              {label}
            </NavLink>
          ))}
          {needsOnboarding && (
            <NavLink to="/onboarding" className="whitespace-nowrap rounded-lg bg-amber-100 px-3 py-2 text-sm font-semibold text-amber-900 dark:bg-amber-900/40 dark:text-amber-200">
              Finish setup →
            </NavLink>
          )}
          <div className="mt-4 hidden text-xs text-slate-500 md:block">
            {st && <>Broker: <b>{st.broker}</b><br />Confidence: <b>{st.confidence_source?.replace(/_/g, ' ')}</b>{st.last_scan && <><br />Last scan: {st.last_scan.date}</>}</>}
          </div>
        </nav>
        <main className="min-w-0 flex-1">
          {st?.demo_preparing && <div className="card mb-4 text-sm">Preparing demo data (replaying 6 months of synthetic trading)… this takes ~20 seconds.</div>}
          {needsOnboarding && location.pathname === '/' && (
            <div className="card mb-4 flex flex-wrap items-center justify-between gap-2 border-amber-300 bg-amber-50 dark:border-amber-800 dark:bg-amber-950">
              <span className="text-sm">You're exploring the demo. Set up your account, mode and risk level when you're ready.</span>
              <button className="btn-primary" onClick={() => nav('/onboarding')}>Start setup</button>
            </div>
          )}
          <Routes>
            <Route path="/" element={<Dashboard status={st} />} />
            <Route path="/signals" element={<Signals />} />
            <Route path="/lab" element={<StrategyLab />} />
            <Route path="/lab/:name" element={<StrategyLab />} />
            <Route path="/confidence" element={<Confidence />} />
            <Route path="/journal" element={<Journal />} />
            <Route path="/drift" element={<Drift />} />
            <Route path="/settings" element={<Settings onChange={() => { status.reload(); onb.reload() }} />} />
            <Route path="/onboarding" element={<Onboarding onDone={() => { status.reload(); onb.reload(); nav('/') }} />} />
          </Routes>
        </main>
      </div>
      <Modal open={killOpen} onClose={() => setKillOpen(false)} title={st?.kill_switch ? 'Release the kill switch?' : 'Engage the kill switch?'}>
        {st?.kill_switch ? (
          <p className="text-sm">New trades will be allowed again, subject to every risk check.</p>
        ) : (
          <div className="space-y-3 text-sm">
            <p>This immediately <b>halts all new trades</b> and <b>cancels pending entry orders</b>. Open positions keep their broker-side stop-loss and take-profit orders.</p>
            <label className="flex items-center gap-2"><input type="checkbox" checked={flatten} onChange={(e) => setFlatten(e.target.checked)} /> Also close all open positions at market now</label>
          </div>
        )}
        <div className="mt-4 flex justify-end gap-2">
          <button className="btn-ghost" onClick={() => setKillOpen(false)}>Cancel</button>
          <button className={st?.kill_switch ? 'btn-primary' : 'btn-danger'} disabled={busy} onClick={toggleKill}>
            {st?.kill_switch ? 'Release' : flatten ? 'Kill + close everything' : 'Engage kill switch'}
          </button>
        </div>
      </Modal>
    </GlossaryProvider>
  )
}
