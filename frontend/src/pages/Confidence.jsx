import { CartesianGrid, ComposedChart, Line, ResponsiveContainer, Scatter, Tooltip, XAxis, YAxis } from 'recharts'
import { fmt, useApi } from '../api'
import { Badge, Empty, ErrorBox, Loading, Section, Stat, Term } from '../components/ui'

export default function Confidence() {
  const { data: r, error, loading } = useApi('/confidence')
  if (loading) return <Loading />
  if (error) return <ErrorBox error={error} />
  if (r.missing) return <Empty>The confidence model has not been trained yet. Run <code>make research</code> (or <code>swingdesk confidence</code>).</Empty>
  const w = r.walk_forward_oos
  const bins = w.calibration_bins.map((b) => ({ predicted: b.predicted, observed: b.observed, n: b.n }))
  const diag = [{ predicted: 0, ideal: 0 }, { predicted: 1, ideal: 1 }]
  const maxP = Math.min(1, Math.max(0.2, ...bins.map((b) => Math.max(b.predicted, b.observed))) + 0.05)
  return (
    <div className="space-y-4">
      <Section title={<span className="flex items-center gap-2">Confidence model <Badge tone={r.decision.use_model ? 'green' : 'amber'}>{r.decision.use_model ? 'IN USE' : 'FALLBACK: strategy base rates'}</Badge></span>}>
        <p className="text-sm">{r.decision.reason}</p>
        <p className="mt-2 text-xs text-slate-500">{r.model} + {r.calibration} calibration · {r.n_training_trades.toLocaleString()} pre-holdout trades · walk-forward folds {r.folds[0]}–{r.folds[r.folds.length - 1]} (purged, embargoed).</p>
      </Section>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat label={<Term k="Brier score">Brier (model)</Term>} value={fmt.num(w.brier_model, 4)} sub={`baseline ${fmt.num(w.brier_baseline, 4)}`} />
        <Stat label="Brier skill" value={(w.brier_skill >= 0 ? '+' : '') + fmt.num(w.brier_skill, 4)} tone={w.brier_skill > 0 ? 'pos' : 'neg'} sub="> 0 means better than base rates" />
        <Stat label="AUC" value={fmt.num(w.auc, 3)} sub="0.5 = no ranking ability" />
        <Stat label={<Term k="calibration">Calibration error</Term>} value={fmt.num(w.ece, 4)} sub={`${w.n.toLocaleString()} out-of-sample trades`} />
      </div>
      <Section title="Calibration plot (out-of-sample, deciles)">
        <div className="h-72">
          <ResponsiveContainer>
            <ComposedChart margin={{ left: 8, right: 16, top: 8 }}>
              <CartesianGrid strokeOpacity={0.2} />
              <XAxis type="number" dataKey="predicted" domain={[0, maxP]} tickFormatter={(v) => fmt.pct(v, 0)} label={{ value: 'predicted P(target first)', position: 'insideBottom', offset: -2, fontSize: 11 }} height={40} />
              <YAxis type="number" domain={[0, maxP]} tickFormatter={(v) => fmt.pct(v, 0)} width={48} />
              <Tooltip formatter={(v) => fmt.pct(v, 1)} />
              <Line data={diag} dataKey="ideal" stroke="#94a3b8" strokeDasharray="4 4" dot={false} name="perfect calibration" />
              <Scatter data={bins} dataKey="observed" fill="#0f766e" name="observed" line={{ stroke: '#0f766e' }} />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
        <p className="text-xs text-slate-500">Points on the dashed line mean predictions match reality. Observed overall hit rate: {fmt.pct(w.base_rate)}.</p>
      </Section>
      <Section title="Does it pick better trades? (out-of-sample, after costs)">
        <table className="tbl"><thead><tr><th>Trade set</th><th className="text-right">Trades</th><th className="text-right">Expectancy</th></tr></thead>
          <tbody>{Object.entries(r.selection).map(([k, v]) => <tr key={k}><td>{k.replace(/_/g, ' ')}</td><td className="num text-right">{v.n.toLocaleString()}</td><td className="num text-right">{fmt.r(v.expectancy_r, 3)}</td></tr>)}</tbody></table>
      </Section>
      {r.holdout && (
        <Section title={<Term k="holdout">Final holdout (single evaluation)</Term>}>
          <p className="text-sm">{r.holdout.n.toLocaleString()} trades · Brier {fmt.num(r.holdout.brier_model, 4)} vs base {fmt.num(r.holdout.brier_baseline, 4)} → skill <b>{(r.holdout.brier_skill >= 0 ? '+' : '') + fmt.num(r.holdout.brier_skill, 4)}</b> · AUC {fmt.num(r.holdout.auc, 3)} · calibration error {fmt.num(r.holdout.ece, 4)}</p>
        </Section>
      )}
      <Section title="By strategy (out-of-sample)">
        <div className="overflow-x-auto"><table className="tbl"><thead><tr><th>Strategy</th><th className="text-right">Trades</th><th className="text-right">Brier skill</th><th className="text-right">AUC</th></tr></thead>
          <tbody>{Object.entries(r.by_strategy).map(([k, b]) => <tr key={k}><td>{k}</td><td className="num text-right">{b.n.toLocaleString()}</td><td className={`num text-right ${b.brier_skill > 0 ? 'text-emerald-600' : 'text-red-600'}`}>{fmt.num(b.brier_skill, 4)}</td><td className="num text-right">{fmt.num(b.auc, 3)}</td></tr>)}</tbody></table></div>
      </Section>
    </div>
  )
}
