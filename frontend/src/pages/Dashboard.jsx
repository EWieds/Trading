import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Link } from 'react-router-dom'
import { fmt, useApi } from '../api'
import { Badge, Bar, Empty, ErrorBox, Loading, Section, Stat, Term } from '../components/ui'
import SignalCard from '../components/SignalCard'

export default function Dashboard({ status }) {
  const { data, error, loading, reload } = useApi('/dashboard', { interval: 30000 })
  if (loading) return <Loading />
  if (error) return <ErrorBox error={error} />
  const r = data.risk || {}
  const eq = data.equity || []
  const first = eq[0]?.equity
  const last = eq[eq.length - 1]?.equity
  const approved = data.signals.filter((s) => s.decision === 'APPROVED')
  const blocked = data.signals.filter((s) => s.decision !== 'APPROVED')
  return (
    <div className="space-y-4">
      <ResearchBanner status={data.status} />
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat label="Account equity" value={fmt.money(r.equity)}
          sub={first ? <>Since start: <span className={last >= first ? 'text-emerald-600' : 'text-red-600'}>{fmt.pct(last / first - 1)}</span></> : null} />
        <Stat label="Today" value={fmt.pct(r.day_change_pct, 2)} tone={r.day_change_pct >= 0 ? 'pos' : 'neg'}
          sub={<>Halt at −{fmt.pct(r.max_daily_loss, 1)} / day, −{fmt.pct(r.max_weekly_loss, 1)} / week</>} />
        <div className="card">
          <div className="label"><Term k="portfolio heat">Risk heat</Term></div>
          <div className="num text-2xl font-semibold">{fmt.pct(r.heat_pct, 2)}</div>
          <div className="mt-2"><Bar value={r.heat_pct || 0} max={r.max_heat_pct || 1} /></div>
          <div className="mt-1 text-xs text-slate-500">limit {fmt.pct(r.max_heat_pct, 1)} of equity at risk</div>
        </div>
        <Stat label="Open positions" value={`${r.positions ?? 0} / ${r.max_positions ?? '—'}`}
          sub={<>Exposure {fmt.pct(r.gross_exposure_pct, 0)} of equity</>} />
      </div>

      <Section title="Equity curve" right={<span className="text-xs text-slate-500">{status?.mode} · {eq.length} days</span>}>
        {eq.length < 2 ? <Empty>No equity history yet. It builds up daily once trading runs.</Empty> : (
          <div className="h-64">
            <ResponsiveContainer>
              <AreaChart data={eq} margin={{ left: 8, right: 8, top: 8 }}>
                <defs><linearGradient id="eqg" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stopColor="#0f766e" stopOpacity={0.35} /><stop offset="1" stopColor="#0f766e" stopOpacity={0} /></linearGradient></defs>
                <CartesianGrid strokeDasharray="3 3" strokeOpacity={0.2} />
                <XAxis dataKey="date" tick={{ fontSize: 11 }} minTickGap={40} />
                <YAxis tick={{ fontSize: 11 }} domain={['auto', 'auto']} tickFormatter={(v) => `$${(v / 1000).toFixed(0)}k`} width={48} />
                <Tooltip formatter={(v) => fmt.money(v)} />
                <Area dataKey="equity" stroke="#0f766e" strokeWidth={2} fill="url(#eqg)" />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        )}
      </Section>

      <Section title="Open positions">
        {data.positions.length === 0 ? <Empty>No open positions.</Empty> : (
          <div className="overflow-x-auto">
            <table className="tbl">
              <thead><tr><th>Symbol</th><th>Strategy</th><th className="text-right">Qty</th><th className="text-right">Entry</th><th className="text-right">Last</th><th className="text-right"><Term k="stop">Stop</Term></th><th className="text-right"><Term k="target">Target</Term></th><th className="text-right">P&L</th><th className="text-right">Open <Term k="R">R</Term></th></tr></thead>
              <tbody>
                {data.positions.map((p) => (
                  <tr key={p.symbol}>
                    <td className="font-semibold">{p.symbol}<div className="text-xs font-normal text-slate-500">{p.sector}</div></td>
                    <td className="text-xs">{p.strategy || 'external'}<div className="text-slate-500">since {p.entry_date || '—'}</div></td>
                    <td className="num text-right">{p.qty}</td><td className="num text-right">{fmt.px(p.entry)}</td><td className="num text-right">{fmt.px(p.last)}</td>
                    <td className="num text-right">{fmt.px(p.stop)}</td><td className="num text-right">{fmt.px(p.target)}</td>
                    <td className={`num text-right ${p.pnl >= 0 ? 'text-emerald-600' : 'text-red-600'}`}>{fmt.money(p.pnl)}</td>
                    <td className="num text-right">{fmt.r(p.r_open)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Section>

      <Section title={<>Today's signals {data.signal_date && <span className="text-sm font-normal text-slate-500">· {data.signal_date}</span>}</>}
        right={<Link to="/signals" className="text-sm text-teal-700 hover:underline dark:text-teal-400">All signals →</Link>}>
        {data.signals.length === 0 ? <Empty>No setups on the last scan.</Empty> : (
          <div className="space-y-3">
            {approved.map((s) => <SignalCard key={s.id} s={s} />)}
            {blocked.length > 0 && (
              <details className="rounded-lg border border-slate-200 p-3 dark:border-slate-800">
                <summary className="cursor-pointer text-sm font-medium">{blocked.length} setup(s) found but blocked by the trade gate or risk engine</summary>
                <div className="mt-3 space-y-3">{blocked.slice(0, 30).map((s) => <SignalCard key={s.id} s={s} compact />)}</div>
              </details>
            )}
          </div>
        )}
      </Section>

      <Section title="Recent notifications">
        {data.notifications.length === 0 ? <Empty>Nothing yet.</Empty> : (
          <ul className="divide-y divide-slate-100 dark:divide-slate-800">
            {data.notifications.map((n) => (
              <li key={n.id} className="py-2 text-sm">
                <div className="flex items-center gap-2"><Badge tone={n.level === 'critical' ? 'red' : n.level === 'warning' ? 'amber' : 'slate'}>{n.level}</Badge><b>{n.title}</b><span className="ml-auto text-xs text-slate-500">{n.ts.replace('T', ' ')}</span></div>
                <div className="mt-1 whitespace-pre-line text-slate-600 dark:text-slate-400">{n.body}</div>
              </li>
            ))}
          </ul>
        )}
      </Section>
      <button className="btn-ghost" onClick={reload}>Refresh</button>
    </div>
  )
}

function ResearchBanner({ status }) {
  if (!status) return null
  const ok = (status.accepted_strategies || []).length > 0
  return (
    <div className={`card ${ok ? 'border-emerald-300 bg-emerald-50 dark:border-emerald-900 dark:bg-emerald-950' : 'border-amber-300 bg-amber-50 dark:border-amber-900 dark:bg-amber-950'}`}>
      <div className="text-sm">
        <b>Research verdict (real data):</b> {status.research_headline}{' '}
        <Link to="/lab" className="font-medium text-teal-700 underline dark:text-teal-400">See the report cards</Link>
        {status.demo && <span className="block pt-1 text-xs text-slate-600 dark:text-slate-400">The demo below pretends three strategies were accepted so you can see the full workflow. It uses synthetic prices.</span>}
      </div>
    </div>
  )
}
