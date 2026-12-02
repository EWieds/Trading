import { fmt } from '../api'
import { Badge, statusTone, Term } from './ui'

export default function SignalCard({ s, compact = false }) {
  const ok = s.decision === 'APPROVED'
  return (
    <div className={`rounded-lg border p-3 ${ok ? 'border-emerald-300 dark:border-emerald-800' : 'border-slate-200 dark:border-slate-800'}`}>
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-base font-bold">{s.symbol}</span>
        <Badge tone={statusTone(s.decision)}>{s.decision}</Badge>
        <span className="text-sm text-slate-600 dark:text-slate-400">{s.strategy.replace(/_/g, ' ')}</span>
        {s.strategy_status !== 'ACCEPTED' && <Badge tone="red">strategy not validated</Badge>}
        <span className="ml-auto text-xs text-slate-500">{s.date} · {s.status}</span>
      </div>
      <div className="mt-2 grid grid-cols-3 gap-2 text-sm sm:grid-cols-6">
        <Kv k="Entry ~" v={fmt.px(s.entry)} />
        <Kv k={<Term k="stop">Stop</Term>} v={fmt.px(s.stop)} />
        <Kv k={<Term k="target">Target</Term>} v={fmt.px(s.target)} />
        <Kv k={<Term k="R-multiple">R</Term>} v={fmt.num(s.r)} />
        <Kv k={<Term k="confidence">Confidence</Term>} v={fmt.pct(s.probability, 0)} />
        <Kv k={<Term k="EV">EV</Term>} v={fmt.r(s.ev)} />
      </div>
      {ok && <div className="mt-2 text-sm">Suggested size: <b className="num">{s.shares}</b> shares, risking <b className="num">{fmt.money(s.risk_dollars, 2)}</b></div>}
      {!compact && s.why?.length > 0 && (
        <ul className="mt-2 list-disc space-y-0.5 pl-5 text-sm text-slate-700 dark:text-slate-300">{s.why.map((w, i) => <li key={i}>{w}</li>)}</ul>
      )}
      {compact && s.why?.length > 0 && <div className="mt-1 text-xs text-slate-600 dark:text-slate-400">{s.why[0]}</div>}
      {!ok && s.reasons?.length > 0 && (
        <div className="mt-2 text-xs text-red-700 dark:text-red-400"><b>Blocked because:</b> {s.reasons.slice(0, 4).join(' · ')}</div>
      )}
    </div>
  )
}

function Kv({ k, v }) {
  return <div><div className="text-[11px] uppercase tracking-wide text-slate-500">{k}</div><div className="num font-medium">{v}</div></div>
}
