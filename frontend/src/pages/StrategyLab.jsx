import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { Bar as RBar, BarChart, CartesianGrid, Cell, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api, fmt, useApi } from '../api'
import { Badge, Empty, ErrorBox, Loading, Section, Stat, statusTone, Term } from '../components/ui'

export default function StrategyLab() {
  const { name } = useParams()
  return name ? <ReportCard name={name} /> : <LabHome />
}

function LabHome() {
  const [tab, setTab] = useState('strategies')
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2">
        {[['strategies', 'Strategies'], ['experiments', 'Experiments'], ['trials', 'Trial registry'], ['holdout', 'Holdout access log']].map(([k, l]) => (
          <button key={k} className={tab === k ? 'btn-primary' : 'btn-ghost'} onClick={() => setTab(k)}>{l}</button>
        ))}
      </div>
      {tab === 'strategies' && <StrategyList />}
      {tab === 'trials' && <Trials />}
      {tab === 'experiments' && <LeverageExperiment />}
      {tab === 'holdout' && <HoldoutLog />}
    </div>
  )
}

function StrategyList() {
  const { data, error, loading, reload } = useApi('/strategies')
  const rs = useApi('/research/status', { interval: 5000 })
  const nav = useNavigate()
  const [msg, setMsg] = useState(null)
  if (loading) return <Loading />
  if (error) return <ErrorBox error={error} />
  async function run() {
    setMsg(null)
    try { await api('/research/run', { method: 'POST', body: { holdout: false } }); setMsg('Research started (train + validation only; the holdout stays locked). This takes ~15 minutes.'); rs.reload() }
    catch (e) { setMsg(e.message) }
  }
  const accepted = data.strategies.filter((s) => s.status === 'ACCEPTED').length
  return (
    <>
      <Section title="Strategy lab" right={<button className="btn-ghost" disabled={rs.data?.running} onClick={run}>{rs.data?.running ? 'Research running…' : 'Re-run research'}</button>}>
        <div className={`rounded-lg p-3 text-sm ${accepted ? 'bg-emerald-50 dark:bg-emerald-950' : 'bg-amber-50 dark:bg-amber-950'}`}>
          <b>{data.headline || 'No research run yet.'}</b>
          {data.generated && <span className="text-slate-600 dark:text-slate-400"> Run {data.run_id} · {data.generated} · {data.n_trials_total} configurations ever tried · point-in-time data coverage {fmt.pct(data.coverage?.mean, 0)} (worst year {fmt.pct(data.coverage?.min, 0)}).</span>}
        </div>
        {msg && <p className="mt-2 text-sm">{msg}</p>}
        {rs.data?.result && <p className="mt-2 text-sm">Last run: {rs.data.result} <button className="underline" onClick={reload}>refresh</button></p>}
      </Section>
      <div className="grid gap-3 md:grid-cols-2">
        {data.strategies.map((s) => (
          <button key={s.strategy} onClick={() => s.has_report && nav(`/lab/${s.strategy}`)} className="card text-left transition hover:border-teal-500 disabled:opacity-60" disabled={!s.has_report}>
            <div className="flex items-center gap-2">
              <span className="font-semibold">{s.title}</span>
              <Badge tone={statusTone(s.status)}>{s.status.replace('_', ' ')}</Badge>
              <span className="ml-auto text-xs text-slate-500">{s.family}</span>
            </div>
            <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">{s.description}</p>
            {s.kind === 'portfolio' && s.summary?.validation_sharpe != null && (
              <div className="mt-2 grid grid-cols-3 gap-2 text-xs">
                <div><div className="text-slate-500">Validation Sharpe</div><div className="num font-semibold">{fmt.num(s.summary.validation_sharpe)}</div></div>
                <div><div className="text-slate-500">Alpha / yr (t)</div><div className="num font-semibold">{fmt.pct(s.summary.validation_alpha)} ({fmt.num(s.summary.validation_alpha_t)})</div></div>
                <div><div className="text-slate-500">Holdout CAGR</div><div className="num font-semibold">{fmt.pct(s.summary.holdout_cagr)}</div></div>
              </div>
            )}
            {s.summary?.validation_trades != null && (
              <div className="mt-2 grid grid-cols-3 gap-2 text-xs">
                <div><div className="text-slate-500">Validation</div><div className="num font-semibold">{fmt.r(s.summary.validation_expectancy_r, 3)} · {s.summary.validation_trades}</div></div>
                <div><div className="text-slate-500">Holdout</div><div className="num font-semibold">{fmt.r(s.summary.holdout_expectancy_r, 3)} · {s.summary.holdout_trades ?? '—'}</div></div>
                <div><div className="text-slate-500"><Term k="deflated Sharpe">DSR</Term></div><div className="num font-semibold">{fmt.num(s.summary.dsr, 3)}</div></div>
              </div>
            )}
            {s.summary?.failed_gates?.length > 0 && <div className="mt-2 text-xs text-red-700 dark:text-red-400">Failed: {s.summary.failed_gates.join(', ').replace(/_/g, ' ')}</div>}
          </button>
        ))}
      </div>
    </>
  )
}

function ReportCard({ name }) {
  const { data: c, error, loading } = useApi(`/strategies/${name}`)
  const [msg, setMsg] = useState(null)
  if (loading) return <Loading />
  if (error) return <ErrorBox error={error} />
  if (c.kind === 'portfolio') return <PortfolioCard c={c} />
  const v = c.validation, vt = v.trades, pf = v.portfolio, spy = c.benchmarks.spy.validation, rb = c.benchmarks.random
  async function decide(action) {
    try { const r = await api(`/strategies/${name}/decision`, { method: 'POST', body: { action } }); setMsg(`Status is now ${r.status}`) }
    catch (e) { setMsg(e.message) }
  }
  const regimes = Object.entries(c.robustness.regimes).map(([k, r]) => ({ name: k.replace('_', ' '), exp: r.expectancy_r, n: r.n }))
  const episodes = Object.entries(c.robustness.episodes).map(([k, r]) => ({ name: k, exp: r.expectancy_r, n: r.n }))
  return (
    <div className="space-y-4">
      <Link to="/lab" className="text-sm text-teal-700 hover:underline dark:text-teal-400">← All strategies</Link>
      <Section title={<span className="flex flex-wrap items-center gap-2">{c.title} <Badge tone={statusTone(c.status)}>{c.status}</Badge></span>}
        right={<div className="flex flex-wrap gap-2"><button className="btn-ghost" onClick={() => decide('reject')}>Reject</button><button className="btn-ghost" title="Forward-test with simulated money in PAPER mode only" onClick={() => decide('paper_candidate')}>Paper-test only</button><button className="btn-ghost" onClick={() => decide('accept')}>Accept</button></div>}>
        <p className="text-sm">{c.description}</p>
        <p className={`mt-2 rounded-lg p-3 text-sm ${c.status === 'ACCEPTED' ? 'bg-emerald-50 dark:bg-emerald-950' : 'bg-red-50 dark:bg-red-950'}`}>{c.verdict}</p>
        <p className="mt-2 text-xs text-slate-500"><b>Paper-test only</b> lets a rejected strategy place trades in PAPER mode (simulated money, half normal risk) to gather new out-of-sample evidence. It never trades or alerts in other modes and never unlocks live trading.</p>
        {msg && <p className="mt-2 text-sm">{msg}</p>}
        <div className="mt-2 break-all text-xs text-slate-500">Parameters chosen on the train window only: <code>{JSON.stringify(c.params).replace(/,/g, ', ')}</code> · run {c.run_id}</div>
      </Section>

      <Section title="Acceptance gates">
        <div className="overflow-x-auto">
          <table className="tbl">
            <thead><tr><th>Gate</th><th>Result</th><th>Value</th><th>Needs</th><th className="hidden md:table-cell">Why it matters</th></tr></thead>
            <tbody>{c.gates.map((g) => (
              <tr key={g.name}>
                <td className="font-medium">{g.name.replace(/_/g, ' ')}<div className="text-xs text-slate-500">{g.stage}</div></td>
                <td><Badge tone={g.passed ? 'green' : 'red'}>{g.passed ? 'PASS' : 'FAIL'}</Badge></td>
                <td className="num break-all text-xs">{typeof g.value === 'object' ? JSON.stringify(g.value) : String(g.value)}</td>
                <td className="num break-all text-xs">{typeof g.threshold === 'object' ? JSON.stringify(g.threshold) : String(g.threshold)}</td>
                <td className="hidden text-xs text-slate-600 md:table-cell dark:text-slate-400">{g.explanation}</td>
              </tr>))}
            </tbody>
          </table>
        </div>
      </Section>

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat label={<>Validation <Term k="expectancy">expectancy</Term></>} value={fmt.r(vt.expectancy_r, 3)} tone={vt.expectancy_r > 0 ? 'pos' : 'neg'}
          sub={<>95% CI [{fmt.num(v.bootstrap_expectancy.lo, 3)}, {fmt.num(v.bootstrap_expectancy.hi, 3)}] · {vt.n_trades} trades</>} />
        <Stat label="Win rate" value={fmt.pct(vt.win_rate)} sub={<>avg cost {fmt.num(vt.avg_cost_r, 3)}R per trade</>} />
        <Stat label={<Term k="Sharpe ratio">Sharpe (portfolio)</Term>} value={fmt.num(pf.sharpe)} sub={<>SPY same period: {fmt.num(spy.sharpe)}</>} />
        <Stat label={<Term k="drawdown">Max drawdown</Term>} value={fmt.pct(pf.max_drawdown)} sub={<>CAGR {fmt.pct(pf.cagr)} vs SPY {fmt.pct(spy.cagr)}</>} />
      </div>

      <Section title={`Validation equity (${v.window[0]} → ${v.window[1]}, costs included)`}>
        <div className="h-56"><ResponsiveContainer><LineChart data={v.equity_curve}><CartesianGrid strokeOpacity={0.2} /><XAxis dataKey="date" tick={{ fontSize: 11 }} minTickGap={50} /><YAxis tick={{ fontSize: 11 }} domain={['auto', 'auto']} width={56} tickFormatter={(x) => `$${(x / 1000).toFixed(0)}k`} /><Tooltip formatter={(x) => fmt.money(x)} /><Line dataKey="equity" dot={false} stroke="#0f766e" strokeWidth={2} /></LineChart></ResponsiveContainer></div>
      </Section>

      <div className="grid gap-4 lg:grid-cols-2">
        <Section title={<Term k="random baseline">vs. random entries</Term>}>
          <p className="text-sm">Strategy {fmt.r(rb.strategy_expectancy_r, 3)} vs random mean {fmt.r(rb.mean_expectancy_r, 3)} (95th pct {fmt.r(rb.p95_expectancy_r, 3)}) over {rb.runs} runs. p-value {fmt.num(rb.p_value, 3)}.</p>
          <p className="mt-2 text-xs text-slate-500">{rb.explanation}</p>
        </Section>
        <Section title={<Term k="deflated Sharpe">Multiple-testing correction</Term>}>
          <p className="text-sm">{c.multiple_testing.explanation}</p>
          <p className="mt-2 text-sm">Train Sharpe {fmt.num(c.multiple_testing.sr_annual)} vs luck threshold {fmt.num(c.multiple_testing.sr0_annual)} → deflated Sharpe <b>{fmt.num(c.multiple_testing.dsr, 3)}</b> (probabilistic Sharpe {fmt.num(c.multiple_testing.psr, 3)}).</p>
        </Section>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Section title="Market regimes (train + validation)"><ExpBars data={regimes} /></Section>
        <Section title="Historical episodes"><ExpBars data={episodes} small /></Section>
      </div>

      <Section title={<Term k="walk-forward">Walk-forward (yearly re-selection, purged + embargoed)</Term>}>
        <p className="mb-2 text-sm">Out-of-sample: {c.walk_forward.oos_all.n_trades} trades at {fmt.r(c.walk_forward.oos_all.expectancy_r, 3)}. Parameters changed {c.walk_forward.distinct_param_choices} times across {c.walk_forward.folds.length} folds.</p>
        <div className="h-48"><ResponsiveContainer><BarChart data={c.walk_forward.folds.map((f) => ({ name: f.fold.replace('wf_', ''), exp: f.oos_expectancy_r }))}><CartesianGrid strokeOpacity={0.2} /><XAxis dataKey="name" tick={{ fontSize: 11 }} /><YAxis tick={{ fontSize: 11 }} width={44} /><Tooltip formatter={(x) => fmt.r(x, 3)} /><ReferenceLine y={0} stroke="#888" /><RBar dataKey="exp">{c.walk_forward.folds.map((f, i) => <Cell key={i} fill={f.oos_expectancy_r >= 0 ? '#0f766e' : '#dc2626'} />)}</RBar></BarChart></ResponsiveContainer></div>
      </Section>

      <Section title="Parameter sensitivity (train)">
        <p className="mb-2 text-sm">{fmt.pct(c.sensitivity.positive_share, 0)} of {c.sensitivity.grid_size} grid points have positive expectancy. Chosen {fmt.r(c.sensitivity.chosen_expectancy_r, 3)} vs neighbours {fmt.r(c.sensitivity.neighbour_mean_expectancy_r, 3)}.</p>
        {c.sensitivity.heatmap && <Heatmap h={c.sensitivity.heatmap} chosen={c.params} />}
      </Section>

      <Section title={<Term k="holdout">Final holdout (evaluated once)</Term>}>
        {c.holdout ? (
          <div className="space-y-2 text-sm">
            <p>{c.holdout.window.start} → {c.holdout.window.end}: <b>{c.holdout.trades.n_trades}</b> trades, expectancy <b>{fmt.r(c.holdout.trades.expectancy_r, 3)}</b>, win rate {fmt.pct(c.holdout.trades.win_rate)}. Portfolio CAGR {fmt.pct(c.holdout.portfolio.cagr)}, Sharpe {fmt.num(c.holdout.portfolio.sharpe)}, max DD {fmt.pct(c.holdout.portfolio.max_drawdown)} (SPY: CAGR {fmt.pct(c.holdout.spy.cagr)}, Sharpe {fmt.num(c.holdout.spy.sharpe)}).</p>
            {c.holdout_status && <p className="text-xs text-slate-500">{c.holdout_status}</p>}
            <p className="text-xs text-slate-500">Holdout evaluations ever run for this strategy family: {c.holdout_family_evaluations}.</p>
          </div>
        ) : <Empty>Not evaluated yet.</Empty>}
      </Section>

      <Section title="Data limitations (read this)">
        <ul className="list-disc space-y-1 pl-5 text-sm">
          {c.data_disclosure.universe.map((n, i) => <li key={i}>{n}</li>)}
          <li><Term k="survivorship bias">Survivorship</Term>: point-in-time members with price data averaged {fmt.pct(c.data_disclosure.coverage.mean_coverage, 0)} (worst year {fmt.pct(c.data_disclosure.coverage.min_coverage, 0)}). {c.data_disclosure.coverage.interpretation}</li>
          <li>{c.data_disclosure.execution}</li>
        </ul>
      </Section>
    </div>
  )
}

function ExpBars({ data, small }) {
  return (
    <div className={small ? 'h-72' : 'h-48'}>
      <ResponsiveContainer>
        <BarChart data={data} layout="vertical" margin={{ left: 10 }}>
          <CartesianGrid strokeOpacity={0.2} />
          <XAxis type="number" tick={{ fontSize: 11 }} />
          <YAxis type="category" dataKey="name" width={small ? 150 : 90} tick={{ fontSize: 11 }} />
          <Tooltip formatter={(x, _n, p) => [`${fmt.r(x, 3)} (${p.payload.n} trades)`, 'expectancy']} />
          <ReferenceLine x={0} stroke="#888" />
          <RBar dataKey="exp">{data.map((d, i) => <Cell key={i} fill={d.exp >= 0 ? '#0f766e' : '#dc2626'} />)}</RBar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}

function Heatmap({ h, chosen }) {
  const xs = [...new Set(h.cells.map((c) => c.x))]
  const ys = [...new Set(h.cells.map((c) => c.y))]
  const vals = h.cells.map((c) => c.expectancy_r).filter((v) => v != null)
  const m = Math.max(0.05, ...vals.map(Math.abs))
  const color = (v) => v == null ? 'transparent' : v >= 0 ? `rgba(15,118,110,${0.15 + 0.85 * v / m})` : `rgba(220,38,38,${0.15 + 0.85 * -v / m})`
  return (
    <div className="overflow-x-auto">
      <table className="text-xs">
        <thead><tr><th className="p-1 text-left">{h.y_param} ↓ / {h.x_param} →</th>{xs.map((x) => <th key={x} className="p-1">{x}</th>)}</tr></thead>
        <tbody>{ys.map((y) => (
          <tr key={y}><th className="p-1 text-left">{y}</th>{xs.map((x) => {
            const cell = h.cells.find((c) => c.x === x && c.y === y)
            const isChosen = chosen[h.x_param] === x && chosen[h.y_param] === y
            return <td key={x} className={`num min-w-16 p-2 text-center ${isChosen ? 'ring-2 ring-slate-900 dark:ring-white' : ''}`} style={{ background: color(cell?.expectancy_r) }}>{fmt.num(cell?.expectancy_r, 3)}</td>
          })}</tr>))}
        </tbody>
      </table>
      {h.averaged_over.length > 0 && <p className="mt-1 text-xs text-slate-500">Averaged over: {h.averaged_over.join(', ')}. Outlined cell = chosen.</p>}
    </div>
  )
}

function Trials() {
  const { data, error, loading } = useApi('/trials')
  if (loading) return <Loading />
  if (error) return <ErrorBox error={error} />
  return (
    <Section title={`Trial registry · ${data.n_distinct} distinct configurations ever evaluated`}>
      <p className="mb-2 text-sm text-slate-600 dark:text-slate-400">Every variant tried is recorded here and counted in the <Term k="deflated Sharpe">deflated Sharpe</Term> correction. Stats shown are train-window only.</p>
      <div className="max-h-[60vh] overflow-auto">
        <table className="tbl">
          <thead><tr><th>When</th><th>Strategy</th><th>Params</th><th className="text-right">Trades</th><th className="text-right">Expectancy</th><th className="text-right">Sharpe</th></tr></thead>
          <tbody>{data.trials.map((t) => (
            <tr key={t.id}><td className="text-xs">{t.ts.slice(0, 16).replace('T', ' ')}</td><td>{t.strategy}</td><td className="text-xs"><code>{JSON.stringify(t.params)}</code></td>
              <td className="num text-right">{t.n_trades}</td><td className="num text-right">{fmt.r(t.expectancy_r, 3)}</td><td className="num text-right">{fmt.num(t.sharpe)}</td></tr>))}
          </tbody>
        </table>
      </div>
    </Section>
  )
}

function HoldoutLog() {
  const { data, error, loading } = useApi('/holdout-log')
  if (loading) return <Loading />
  if (error) return <ErrorBox error={error} />
  return (
    <Section title="Holdout access log">
      <p className="mb-2 text-sm text-slate-600 dark:text-slate-400">The final holdout can be evaluated exactly once per configuration. Every attempt, granted or denied, is logged permanently.</p>
      {data.length === 0 ? <Empty>No holdout access yet.</Empty> : (
        <div className="overflow-x-auto"><table className="tbl">
          <thead><tr><th>When</th><th>Strategy</th><th>Config</th><th>Result</th><th>Reason</th></tr></thead>
          <tbody>{data.map((a) => (
            <tr key={a.id}><td className="text-xs">{a.ts.slice(0, 19).replace('T', ' ')}</td><td>{a.strategy}</td><td className="text-xs"><code>{a.config_hash}</code></td>
              <td><Badge tone={a.granted ? 'green' : 'red'}>{a.granted ? 'granted' : 'denied'}</Badge></td><td className="text-xs">{a.reason}</td></tr>))}
          </tbody></table></div>
      )}
    </Section>
  )
}

function PortfolioCard({ c }) {
  const v = c.validation, b = c.benchmarks
  const rows = [
    ['CAGR', fmt.pct(v.cagr), fmt.pct(b.spy.cagr), fmt.pct(b.equal_weight.cagr)],
    ['Sharpe', fmt.num(v.sharpe), fmt.num(b.spy.sharpe), fmt.num(b.equal_weight.sharpe)],
    ['Max drawdown', fmt.pct(v.max_drawdown), fmt.pct(b.spy.max_drawdown), fmt.pct(b.equal_weight.max_drawdown)],
    ['Alpha vs SPY / yr (t)', `${fmt.pct(v.alpha_annual)} (${fmt.num(v.alpha_t)})`, '—', `${fmt.pct(b.equal_weight.alpha_annual)} (${fmt.num(b.equal_weight.alpha_t)})`],
    ['Beta', fmt.num(v.beta), '1.00', fmt.num(b.equal_weight.beta)],
  ]
  const years = Object.entries(c.robustness.years).map(([y, r]) => ({ name: y, excess: r.strategy - r.spy }))
  return (
    <div className="space-y-4">
      <Link to="/lab" className="text-sm text-teal-700 hover:underline dark:text-teal-400">← All strategies</Link>
      <Section title={<span className="flex flex-wrap items-center gap-2">{c.title} <Badge tone={statusTone(c.status)}>{c.status}</Badge> <Badge tone="blue">monthly portfolio</Badge></span>}>
        <p className="text-sm">{c.description}</p>
        <p className={`mt-2 rounded-lg p-3 text-sm ${c.status === 'ACCEPTED' ? 'bg-emerald-50 dark:bg-emerald-950' : 'bg-red-50 dark:bg-red-950'}`}>{c.verdict}</p>
        <div className="mt-2 break-all text-xs text-slate-500">Chosen on the train window only: <code>{JSON.stringify(c.params).replace(/,/g, ', ')}</code></div>
      </Section>
      <Section title="Acceptance gates">
        <div className="overflow-x-auto"><table className="tbl"><thead><tr><th>Gate</th><th>Result</th><th>Value</th><th>Needs</th></tr></thead>
          <tbody>{c.gates.map((g) => (
            <tr key={g.name}><td className="font-medium">{g.name.replace(/_/g, ' ')}<div className="text-xs text-slate-500">{g.explanation}</div></td>
              <td><Badge tone={g.passed ? 'green' : 'red'}>{g.passed ? 'PASS' : 'FAIL'}</Badge></td>
              <td className="num break-all text-xs">{typeof g.value === 'object' ? JSON.stringify(g.value) : String(g.value)}</td>
              <td className="num break-all text-xs">{typeof g.threshold === 'object' ? JSON.stringify(g.threshold) : String(g.threshold)}</td></tr>))}
          </tbody></table></div>
      </Section>
      <Section title={`Validation ${v.window[0]} → ${v.window[1]} (costs included)`}>
        <div className="overflow-x-auto"><table className="tbl"><thead><tr><th></th><th>Strategy</th><th>SPY</th><th>Average stock (equal weight)</th></tr></thead>
          <tbody>{rows.map((r) => <tr key={r[0]}><td>{r[0]}</td>{r.slice(1).map((x, i) => <td key={i} className="num">{x}</td>)}</tr>)}</tbody></table></div>
        <p className="mt-2 text-sm">Random portfolios of the same size: mean Sharpe {fmt.num(b.random.mean_sharpe)}, 95th percentile {fmt.num(b.random.p95_sharpe)}, p = {fmt.num(b.random.p_value, 3)}. <Term k="deflated Sharpe">Deflated Sharpe</Term> {fmt.num(c.multiple_testing.dsr, 3)}.</p>
        <div className="mt-3 h-56"><ResponsiveContainer><LineChart data={v.equity_curve}><CartesianGrid strokeOpacity={0.2} /><XAxis dataKey="date" tick={{ fontSize: 11 }} minTickGap={50} /><YAxis tick={{ fontSize: 11 }} domain={['auto', 'auto']} width={56} tickFormatter={(x) => `$${(x / 1000).toFixed(0)}k`} /><Tooltip formatter={(x) => fmt.money(x)} /><Line dataKey="equity" dot={false} stroke="#0f766e" strokeWidth={2} /></LineChart></ResponsiveContainer></div>
      </Section>
      <Section title="Return vs SPY by calendar year">
        <div className="h-52"><ResponsiveContainer><BarChart data={years}><CartesianGrid strokeOpacity={0.2} /><XAxis dataKey="name" tick={{ fontSize: 11 }} /><YAxis tick={{ fontSize: 11 }} width={48} tickFormatter={(x) => fmt.pct(x, 0)} /><Tooltip formatter={(x) => fmt.pct(x)} /><ReferenceLine y={0} stroke="#888" /><RBar dataKey="excess">{years.map((d, i) => <Cell key={i} fill={d.excess >= 0 ? '#0f766e' : '#dc2626'} />)}</RBar></BarChart></ResponsiveContainer></div>
      </Section>
      <Section title={<Term k="holdout">Final holdout (evaluated once)</Term>}>
        {c.holdout ? (
          <p className="text-sm">{c.holdout.window[0]} → {c.holdout.window[1]}: CAGR <b>{fmt.pct(c.holdout.portfolio.cagr)}</b>, Sharpe {fmt.num(c.holdout.portfolio.sharpe)}, max DD {fmt.pct(c.holdout.portfolio.max_drawdown)}, alpha {fmt.pct(c.holdout.portfolio.alpha_annual)} (t {fmt.num(c.holdout.portfolio.alpha_t)}). SPY: CAGR {fmt.pct(c.holdout.spy.cagr)}, Sharpe {fmt.num(c.holdout.spy.sharpe)}. {c.holdout_status}</p>
        ) : <Empty>Not evaluated.</Empty>}
      </Section>
      <Section title="Data notes"><ul className="list-disc space-y-1 pl-5 text-sm">{c.data_notes.map((n, i) => <li key={i}>{n}</li>)}</ul></Section>
    </div>
  )
}

function LeverageExperiment() {
  const { data: d, error, loading } = useApi('/experiments/leverage')
  if (loading) return <Loading />
  if (error) return <ErrorBox error={error} />
  if (d.missing) return <Empty>No experiments run yet.</Empty>
  return (
    <Section title="Can leverage make random entries with good reward/risk profitable?">
      <p className="mb-2 text-sm">Random entry days, a 2-ATR stop, a 2R or 3R target, {d.window[0]} → {d.window[1]}, costs included, {fmt.pct(d.margin_rate, 0)}/yr interest on borrowed money, 20 random runs per row.
        Benchmark: SPY buy & hold returned <b>{fmt.pct(d.spy.cagr)}</b>/yr (Sharpe {fmt.num(d.spy.sharpe)}, max drawdown {fmt.pct(d.spy.max_drawdown)}).</p>
      <div className="overflow-x-auto"><table className="tbl">
        <thead><tr><th>Target</th><th>Sizing</th><th className="text-right">Hit target</th><th className="text-right">Median CAGR</th><th className="text-right">10th–90th pct</th><th className="text-right">Median max DD</th><th className="text-right">Lost ≥ 50%</th></tr></thead>
        <tbody>{d.results.map((r, i) => (
          <tr key={i}><td>{r.target_r}R</td><td>{r.level}</td><td className="num text-right">{fmt.pct(r.target_hit_rate, 0)}</td>
            <td className={`num text-right ${r.cagr_median >= d.spy.cagr ? 'text-emerald-600' : ''}`}>{fmt.pct(r.cagr_median)}</td>
            <td className="num text-right">{fmt.pct(r.cagr_p10)} – {fmt.pct(r.cagr_p90)}</td>
            <td className="num text-right">{fmt.pct(r.max_dd_median)}</td><td className="num text-right">{r.lost_half_or_more}/{r.runs}</td></tr>))}
        </tbody></table></div>
      <p className="mt-2 text-sm text-slate-600 dark:text-slate-400">A higher target is hit less often, so reward/risk alone creates no edge. Leverage multiplies the small market drift and the losses alike: drawdowns explode long before returns beat simply holding SPY.</p>
    </Section>
  )
}
