import { CartesianGrid, ComposedChart, Line, ResponsiveContainer, Scatter, Tooltip, XAxis, YAxis } from 'recharts'
import { fmt, useApi } from '../api'
import { Badge, Empty, ErrorBox, Loading, Section, Stat, Term } from '../components/ui'

export default function Drift() {
  const { data: d, error, loading } = useApi('/drift')
  if (loading) return <Loading />
  if (error) return <ErrorBox error={error} />
  const pts = (d.trades || []).filter((t) => t.r != null && t.backtest_r != null).map((t) => ({ x: t.backtest_r, y: t.r, s: t.symbol }))
  const lo = Math.min(-1.5, ...pts.map((p) => Math.min(p.x, p.y))), hi = Math.max(2, ...pts.map((p) => Math.max(p.x, p.y)))
  return (
    <div className="space-y-4">
      <Section title={<span className="flex items-center gap-2"><Term k="drift">Paper vs backtest drift</Term> <Badge tone={d.within_tolerance ? 'green' : 'amber'}>{d.within_tolerance ? 'within tolerance' : 'not yet within tolerance'}</Badge></span>}>
        <p className="text-sm">{d.verdict}</p>
        <p className="mt-2 text-xs text-slate-500">For every closed paper trade, SwingDesk re-runs the backtester on the same signal and bars and compares outcomes. Live trading stays locked until drift is within ±{d.tolerance_r}R and entry slippage within {d.slippage_tolerance_bps} bps over at least 20 trades, after 60+ paper days.</p>
      </Section>
      {d.paired_trades > 0 ? (
        <>
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <Stat label="Paper expectancy" value={fmt.r(d.actual_expectancy_r, 3)} />
            <Stat label="Backtest expectancy" value={fmt.r(d.backtest_expectancy_r, 3)} />
            <Stat label="Mean drift" value={fmt.r(d.mean_drift_r, 3)} tone={Math.abs(d.mean_drift_r) <= d.tolerance_r ? 'pos' : 'neg'} />
            <Stat label={<Term k="slippage">Entry slippage</Term>} value={d.avg_entry_slippage_bps == null ? '—' : `${fmt.num(d.avg_entry_slippage_bps, 1)} bps`} />
          </div>
          <Section title="Actual R vs backtest R, per trade">
            <div className="h-72"><ResponsiveContainer><ComposedChart margin={{ left: 8, right: 16 }}>
              <CartesianGrid strokeOpacity={0.2} />
              <XAxis type="number" dataKey="x" domain={[lo, hi]} name="backtest R" tickFormatter={(v) => v.toFixed(1)} label={{ value: 'backtest R', position: 'insideBottom', offset: -2, fontSize: 11 }} height={40} />
              <YAxis type="number" dataKey="y" domain={[lo, hi]} name="paper R" tickFormatter={(v) => v.toFixed(1)} width={40} />
              <Tooltip formatter={(v) => fmt.r(v)} />
              <Line data={[{ x: lo, y: lo }, { x: hi, y: hi }]} dataKey="y" stroke="#94a3b8" strokeDasharray="4 4" dot={false} />
              <Scatter data={pts} fill="#0f766e" />
            </ComposedChart></ResponsiveContainer></div>
          </Section>
        </>
      ) : <Empty>No closed paper trades yet.</Empty>}
    </div>
  )
}
