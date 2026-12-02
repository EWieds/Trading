import { useState } from 'react'
import { api, useApi } from '../api'
import { Badge, ErrorBox, Loading, Section, Term } from '../components/ui'

const PRESETS = {
  conservative: ['Conservative', 'Risk 0.25% of the account per trade, up to 5 positions, pause for the day after a 1% loss.'],
  balanced: ['Balanced', 'Risk 0.5% per trade, up to 8 positions, pause for the day after a 2% loss. A sensible default.'],
  aggressive: ['Aggressive', 'Risk 0.75% per trade, up to 12 positions, pause for the day after a 3% loss. Bigger swings both ways.'],
}

export default function Onboarding({ onDone }) {
  const st = useApi('/onboarding')
  const [step, setStep] = useState(0)
  const [mode, setMode] = useState('ALERTS_ONLY')
  const [preset, setPreset] = useState('balanced')
  const [demo, setDemo] = useState(false)
  const [err, setErr] = useState(null)
  if (st.loading) return <Loading />
  const d = st.data
  const steps = ['Welcome', 'Broker', 'Mode', 'Risk', 'Data']
  async function finish() {
    setErr(null)
    try { await api('/onboarding', { method: 'POST', body: { mode, preset, demo_mode: demo } }); onDone() } catch (e) { setErr(e.message) }
  }
  return (
    <div className="mx-auto max-w-2xl space-y-4">
      <ol className="flex flex-wrap gap-2 text-xs">{steps.map((s, i) => <li key={s}><Badge tone={i === step ? 'blue' : i < step ? 'green' : 'slate'}>{i + 1}. {s}</Badge></li>)}</ol>
      {step === 0 && (
        <Section title="Welcome to SwingDesk">
          <div className="space-y-2 text-sm">
            <p>SwingDesk researches swing-trading strategies (trades held for days to weeks), tests them as strictly as it can against overfitting, and only acts on trades whose odds and reward-to-risk clear your thresholds.</p>
            <p><b>What it cannot promise:</b> profits. Past performance, even honestly tested, does not guarantee future results. If no strategy shows a real edge, SwingDesk says so and won't approve trades.</p>
            <p>You can change everything later in Settings.</p>
          </div>
        </Section>
      )}
      {step === 1 && (
        <Section title="Connect a broker (optional)">
          <div className="space-y-2 text-sm">
            <p>Alpaca paper account: {d.alpaca_paper ? <Badge tone="green">connected</Badge> : <Badge tone="amber">not configured</Badge>}</p>
            {!d.alpaca_paper && <p>To connect, create paper API keys at app.alpaca.markets, put them in a <code>.env</code> file (see <code>.env.example</code>) and restart. Without keys, paper trading uses a built-in mock broker.</p>}
            <p>Telegram alerts: {d.telegram ? <Badge tone="green">configured</Badge> : <Badge>optional</Badge>} · Email alerts: {d.email ? <Badge tone="green">configured</Badge> : <Badge>optional</Badge>}</p>
            <p className="text-xs text-slate-500">Keys live only in your .env file. SwingDesk never shows or logs them.</p>
          </div>
        </Section>
      )}
      {step === 2 && (
        <Section title="How should SwingDesk act?">
          <div className="grid gap-2">
            {[['ALERTS_ONLY', 'Alerts only (recommended to start)', 'You get each signal with entry, stop, target, suggested size and the reasoning. No orders are placed.'],
              ['PAPER', 'Paper trading', 'Orders are placed automatically on a simulated account so you can see real-world fills without risking money.']].map(([m, t, x]) => (
              <button key={m} onClick={() => setMode(m)} className={`rounded-lg border p-3 text-left ${mode === m ? 'border-teal-600 ring-2 ring-teal-600' : 'border-slate-200 dark:border-slate-700'}`}>
                <div className="font-semibold">{t}</div><div className="text-sm text-slate-600 dark:text-slate-400">{x}</div>
              </button>
            ))}
            <p className="text-xs text-slate-500"><Term k="LIVE_RESTRICTED">Live trading</Term> unlocks only after a strategy passes every test and 60+ days of paper trading match the backtest.</p>
          </div>
        </Section>
      )}
      {step === 3 && (
        <Section title="Pick a risk level">
          <div className="grid gap-2">
            {Object.entries(PRESETS).map(([k, [t, x]]) => (
              <button key={k} onClick={() => setPreset(k)} className={`rounded-lg border p-3 text-left ${preset === k ? 'border-teal-600 ring-2 ring-teal-600' : 'border-slate-200 dark:border-slate-700'}`}>
                <div className="font-semibold">{t}</div><div className="text-sm text-slate-600 dark:text-slate-400">{x}</div>
              </button>
            ))}
          </div>
        </Section>
      )}
      {step === 4 && (
        <Section title="Real data or keep exploring the demo?">
          <div className="grid gap-2">
            <button onClick={() => setDemo(false)} className={`rounded-lg border p-3 text-left ${!demo ? 'border-teal-600 ring-2 ring-teal-600' : 'border-slate-200 dark:border-slate-700'}`}>
              <div className="font-semibold">Use real market data</div><div className="text-sm text-slate-600 dark:text-slate-400">Daily scans of the S&P 500 after the close. Run <code>make research</code> once to (re)build strategy report cards.</div>
            </button>
            <button onClick={() => setDemo(true)} className={`rounded-lg border p-3 text-left ${demo ? 'border-teal-600 ring-2 ring-teal-600' : 'border-slate-200 dark:border-slate-700'}`}>
              <div className="font-semibold">Stay in demo mode</div><div className="text-sm text-slate-600 dark:text-slate-400">Synthetic tickers and a mock broker. Nothing is real.</div>
            </button>
          </div>
          <ErrorBox error={err} />
        </Section>
      )}
      <div className="flex justify-between">
        <button className="btn-ghost" disabled={step === 0} onClick={() => setStep(step - 1)}>Back</button>
        {step < steps.length - 1 ? <button className="btn-primary" onClick={() => setStep(step + 1)}>Next</button> : <button className="btn-primary" onClick={finish}>Finish setup</button>}
      </div>
    </div>
  )
}
