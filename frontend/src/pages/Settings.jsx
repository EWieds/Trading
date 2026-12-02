import { useEffect, useState } from 'react'
import { api, fmt, useApi } from '../api'
import { Badge, ErrorBox, Loading, Section, Term } from '../components/ui'

const RISK_FIELDS = [
  ['risk_per_trade', 'Risk per trade', 'pct', 0.001, 'risk_per_trade', 'Share of your account you can lose if the stop is hit.'],
  ['max_positions', 'Max open positions', 'int', 1, 'max_positions', 'How many trades can be open at once.'],
  ['max_portfolio_heat', 'Max portfolio heat', 'pct', 0.005, 'max_portfolio_heat', 'Total at risk across all open trades.'],
  ['max_position_pct', 'Max position size', 'pct', 0.01, 'max_position_pct', 'Largest single position as a share of the account.'],
  ['max_sector_pct', 'Max sector exposure', 'pct', 0.05, 'max_sector_pct', 'Largest combined position in one sector.'],
  ['max_daily_loss', 'Daily loss halt', 'pct', 0.005, 'max_daily_loss', 'Trading stops for the day after losing this much.'],
  ['max_weekly_loss', 'Weekly loss halt', 'pct', 0.005, 'max_weekly_loss', 'Trading stops for the week after losing this much.'],
  ['max_correlation', 'Max correlation with holdings', 'num', 0.05, null, 'Skip trades that move too closely with something you already hold.'],
  ['earnings_buffer_days', 'Earnings buffer (days)', 'int', 1, null, 'Skip trades whose holding period runs into an earnings report.'],
]

export default function Settings({ onChange }) {
  const { data, error, loading, reload } = useApi('/settings')
  if (loading) return <Loading />
  if (error) return <ErrorBox error={error} />
  const refresh = () => { reload(); onChange?.() }
  return (
    <div className="space-y-4">
      <RiskSettings s={data} onSaved={refresh} />
      <TradeGate s={data} onSaved={refresh} />
      <ModeSettings s={data} onSaved={refresh} />
      <AlertSettings s={data} onSaved={refresh} />
      <Section title="Demo mode">
        <p className="mb-2 text-sm">Demo mode uses synthetic tickers and a mock broker. It never touches real data or accounts.</p>
        <button className="btn-ghost" onClick={async () => { await api('/demo', { method: 'POST', body: { enabled: !data.demo_mode } }); refresh() }}>
          {data.demo_mode ? 'Turn demo off (use real data)' : 'Turn demo on'}
        </button>
      </Section>
    </div>
  )
}

function RiskSettings({ s, onSaved }) {
  const [form, setForm] = useState(s.risk)
  const [msg, setMsg] = useState(null)
  const [err, setErr] = useState(null)
  useEffect(() => setForm(s.risk), [s])
  async function save() {
    setErr(null); setMsg(null)
    try { await api('/settings/risk', { method: 'PUT', body: form }); setMsg('Saved.'); onSaved() } catch (e) { setErr(e.message) }
  }
  async function preset(p) {
    setErr(null)
    try { await api('/settings/risk/preset', { method: 'POST', body: { preset: p } }); setMsg(`Applied ${p} preset.`); onSaved() } catch (e) { setErr(e.message) }
  }
  const PRESET_TEXT = {
    conservative: 'Risk 0.25% per trade, at most 5 positions, stop for the day after −1%.',
    balanced: 'Risk 0.5% per trade, at most 8 positions, stop for the day after −2%.',
    aggressive: 'Risk 0.75% per trade, at most 12 positions, stop for the day after −3%.',
  }
  return (
    <Section title="Risk level">
      <div className="grid gap-2 sm:grid-cols-3">
        {Object.keys(s.presets).map((p) => (
          <button key={p} onClick={() => preset(p)} className={`rounded-lg border p-3 text-left ${s.risk.preset === p ? 'border-teal-600 ring-2 ring-teal-600' : 'border-slate-200 dark:border-slate-700'}`}>
            <div className="font-semibold capitalize">{p}</div><div className="text-xs text-slate-600 dark:text-slate-400">{PRESET_TEXT[p]}</div>
          </button>
        ))}
      </div>
      <details className="mt-4">
        <summary className="cursor-pointer text-sm font-medium">Fine-tune individual limits</summary>
        <div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {RISK_FIELDS.map(([k, label, kind, step, hard, help]) => (
            <div key={k}>
              <label className="label" htmlFor={k}>{label}</label>
              <input id={k} className="input num" type="number" step={kind === 'pct' ? step * 100 : step}
                value={kind === 'pct' ? +(form[k] * 100).toFixed(3) : form[k]}
                onChange={(e) => setForm({ ...form, [k]: kind === 'pct' ? Number(e.target.value) / 100 : kind === 'int' ? parseInt(e.target.value || '0') : Number(e.target.value) })} />
              <div className="mt-1 text-xs text-slate-500">{help}{kind === 'pct' && ' (%)'}{hard && s.hard_limits[hard] != null && <> Hard max: <b>{kind === 'pct' ? fmt.pct(s.hard_limits[hard], 1) : s.hard_limits[hard]}</b>.</>}</div>
            </div>
          ))}
        </div>
        <p className="mt-3 text-xs text-slate-500">Position size is also capped at a quarter of the <Term k="Kelly">Kelly</Term> fraction ({fmt.pct(s.risk.kelly_fraction, 0)} of Kelly) and can never exceed the hard limits built into the code.</p>
        <button className="btn-primary mt-3" onClick={save}>Save limits</button>
      </details>
      {msg && <p className="mt-2 text-sm text-emerald-700">{msg}</p>}
      <div className="mt-2"><ErrorBox error={err} /></div>
    </Section>
  )
}

function TradeGate({ s, onSaved }) {
  const [f, setF] = useState(s.confidence)
  const [err, setErr] = useState(null)
  useEffect(() => setF(s.confidence), [s])
  async function save() { setErr(null); try { await api('/settings/confidence', { method: 'PUT', body: f }); onSaved() } catch (e) { setErr(e.message) } }
  return (
    <Section title="Trade gate">
      <p className="mb-3 text-sm">A trade is allowed only if <Term k="EV">expected value</Term> = p×R − (1−p) − costs clears the minimum edge, the reward/risk is high enough, and confidence is high enough.</p>
      <div className="grid gap-3 sm:grid-cols-3">
        <div><label className="label">Minimum edge (R)</label><input className="input num" type="number" step="0.01" value={f.min_edge_r} onChange={(e) => setF({ ...f, min_edge_r: Number(e.target.value) })} /></div>
        <div><label className="label">Minimum <Term k="R-multiple">R-multiple</Term></label><input className="input num" type="number" step="0.1" value={f.min_r_multiple} onChange={(e) => setF({ ...f, min_r_multiple: Number(e.target.value) })} /></div>
        <div><label className="label">Minimum <Term k="confidence">confidence</Term></label><input className="input num" type="number" step="0.01" value={f.min_confidence} onChange={(e) => setF({ ...f, min_confidence: Number(e.target.value) })} /></div>
      </div>
      <button className="btn-primary mt-3" onClick={save}>Save gate</button>
      <div className="mt-2"><ErrorBox error={err} /></div>
    </Section>
  )
}

function ModeSettings({ s, onSaved }) {
  const status = useApi('/status')
  const [phrase, setPhrase] = useState('')
  const conds = useApi(`/live/conditions?confirmation=${encodeURIComponent(phrase)}`, { deps: [phrase] })
  const [err, setErr] = useState(null)
  const [msg, setMsg] = useState(null)
  const mode = status.data?.mode
  async function setMode(m) {
    setErr(null); setMsg(null)
    try { await api('/mode', { method: 'POST', body: { mode: m, confirmation: phrase } }); setMsg(`Mode set to ${m}.`); status.reload(); onSaved() }
    catch (e) { setErr(e.message) }
  }
  return (
    <Section title="Trading mode">
      <div className="grid gap-2 sm:grid-cols-2">
        {[['ALERTS_ONLY', 'Alerts only', 'Find and explain trades and notify you. Never places orders. Recommended until you trust the system.'],
          ['PAPER', 'Paper trading', 'Places bracket orders automatically on a simulated account (Alpaca paper, or a built-in mock broker if no keys).']].map(([m, t, d]) => (
          <button key={m} onClick={() => setMode(m)} className={`rounded-lg border p-3 text-left ${mode === m ? 'border-teal-600 ring-2 ring-teal-600' : 'border-slate-200 dark:border-slate-700'}`}>
            <div className="font-semibold">{t}</div><div className="text-xs text-slate-600 dark:text-slate-400">{d}</div>
          </button>
        ))}
      </div>
      <div className="mt-4 rounded-lg border border-red-200 p-3 dark:border-red-900">
        <div className="flex items-center gap-2"><b className="text-red-700 dark:text-red-400"><Term k="LIVE_RESTRICTED">Live (restricted)</Term></b>{mode === 'LIVE_RESTRICTED' && <Badge tone="red">ACTIVE</Badge>}</div>
        <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">Real money with a capital cap of {fmt.money(s.live.capital_cap)}, a symbol whitelist and at most {s.live.max_orders_per_day} orders/day. Any limit breach drops back to Alerts only automatically. Every condition below must be green.</p>
        <ul className="mt-2 space-y-1 text-sm">
          {conds.data?.conditions.map((c) => (
            <li key={c.name} className="flex gap-2"><span>{c.passed ? '✅' : '❌'}</span><span><b>{c.name.replace(/_/g, ' ')}</b>: <span className="text-slate-600 dark:text-slate-400">{c.detail}</span></span></li>
          ))}
        </ul>
        <label className="label mt-3">Type the confirmation phrase: <code>{conds.data?.phrase}</code></label>
        <input className="input" value={phrase} onChange={(e) => setPhrase(e.target.value)} placeholder="confirmation phrase" autoComplete="off" />
        <button className="btn-danger mt-2" disabled={!conds.data?.conditions.every((c) => c.passed)} onClick={() => setMode('LIVE_RESTRICTED')}>Enable live (restricted)</button>
      </div>
      {msg && <p className="mt-2 text-sm text-emerald-700">{msg}</p>}
      <div className="mt-2"><ErrorBox error={err} /></div>
    </Section>
  )
}

function AlertSettings({ s, onSaved }) {
  const [f, setF] = useState(s.alerts)
  const [res, setRes] = useState(null)
  useEffect(() => setF(s.alerts), [s])
  async function save(next) { setF(next); await api('/settings/alerts', { method: 'PUT', body: next }); onSaved() }
  async function test() { setRes(await api('/alerts/test', { method: 'POST' })) }
  const ch = s.channels
  return (
    <Section title="Alerts">
      <div className="space-y-2 text-sm">
        <label className="flex items-center gap-2"><input type="checkbox" checked={f.in_app} onChange={(e) => save({ ...f, in_app: e.target.checked })} /> In-app notifications</label>
        <label className="flex items-center gap-2"><input type="checkbox" checked={f.telegram} onChange={(e) => save({ ...f, telegram: e.target.checked })} /> Telegram {ch.telegram_configured ? <Badge tone="green">configured</Badge> : <Badge>set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in .env</Badge>}</label>
        <label className="flex items-center gap-2"><input type="checkbox" checked={f.email} onChange={(e) => save({ ...f, email: e.target.checked })} /> Email {ch.email_configured ? <Badge tone="green">configured</Badge> : <Badge>set SMTP_* in .env</Badge>}</label>
        <div className="flex items-center gap-2">Minimum level
          <select className="input w-auto" value={f.min_level} onChange={(e) => save({ ...f, min_level: e.target.value })}>
            {['info', 'warning', 'critical'].map((l) => <option key={l}>{l}</option>)}
          </select>
        </div>
      </div>
      <button className="btn-ghost mt-3" onClick={test}>Send test alert</button>
      {res && <pre className="mt-2 overflow-x-auto rounded bg-slate-100 p-2 text-xs dark:bg-slate-800">{JSON.stringify(res, null, 1)}</pre>}
    </Section>
  )
}
