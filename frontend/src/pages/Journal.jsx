import { useState } from 'react'
import { api, fmt, useApi } from '../api'
import { Badge, Empty, ErrorBox, Loading, Section, Stat, Term } from '../components/ui'

export default function Journal() {
  const { data, error, loading, reload } = useApi('/journal')
  const [editing, setEditing] = useState(null)
  const [note, setNote] = useState('')
  if (loading) return <Loading />
  if (error) return <ErrorBox error={error} />
  const closed = data.filter((t) => t.status === 'CLOSED' && t.r != null)
  const exp = closed.length ? closed.reduce((a, t) => a + t.r, 0) / closed.length : null
  const wins = closed.filter((t) => t.r > 0).length
  const pnl = closed.reduce((a, t) => a + (t.pnl || 0), 0)
  async function save(id) { await api(`/journal/${id}`, { method: 'PATCH', body: { notes: note } }); setEditing(null); reload() }
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat label="Closed trades" value={closed.length} />
        <Stat label={<Term k="expectancy">Expectancy</Term>} value={fmt.r(exp, 3)} tone={exp > 0 ? 'pos' : exp < 0 ? 'neg' : undefined} />
        <Stat label="Win rate" value={closed.length ? fmt.pct(wins / closed.length) : '—'} />
        <Stat label="Realized P&L" value={fmt.money(pnl)} tone={pnl >= 0 ? 'pos' : 'neg'} />
      </div>
      <Section title="Trade journal (auto-logged)">
        {data.length === 0 ? <Empty>No trades yet. Entries appear automatically when orders are placed.</Empty> : (
          <div className="overflow-x-auto">
            <table className="tbl">
              <thead><tr><th>Symbol</th><th>Strategy</th><th>Status</th><th>Entry</th><th>Exit</th><th className="text-right">Qty</th><th className="text-right">P&L</th><th className="text-right">R</th><th className="text-right">Backtest R</th><th>Notes</th></tr></thead>
              <tbody>{data.map((t) => (
                <tr key={t.id}>
                  <td className="font-semibold">{t.symbol}<div className="text-xs font-normal text-slate-500">{t.mode}</div></td>
                  <td className="text-xs">{t.strategy}</td>
                  <td><Badge tone={t.status === 'OPEN' ? 'blue' : t.status === 'CLOSED' ? 'slate' : 'amber'}>{t.status}</Badge></td>
                  <td className="num text-xs">{t.entry_date || '—'}<br />{fmt.px(t.entry_price)}</td>
                  <td className="num text-xs">{t.exit_date || '—'}<br />{fmt.px(t.exit_price)} {t.exit_reason && <span className="text-slate-500">({t.exit_reason})</span>}</td>
                  <td className="num text-right">{t.qty}</td>
                  <td className={`num text-right ${t.pnl > 0 ? 'text-emerald-600' : t.pnl < 0 ? 'text-red-600' : ''}`}>{fmt.money(t.pnl, 2)}</td>
                  <td className="num text-right">{fmt.r(t.r)}</td>
                  <td className="num text-right text-slate-500">{fmt.r(t.backtest_r)}</td>
                  <td className="min-w-40 text-xs">{editing === t.id ? (
                    <div className="flex gap-1"><input className="input py-1" value={note} onChange={(e) => setNote(e.target.value)} autoFocus /><button className="btn-primary py-1" onClick={() => save(t.id)}>Save</button></div>
                  ) : <button className="text-left text-slate-600 hover:underline dark:text-slate-400" onClick={() => { setEditing(t.id); setNote(t.notes || '') }}>{t.notes || 'add note'}</button>}</td>
                </tr>))}
              </tbody>
            </table>
          </div>
        )}
      </Section>
    </div>
  )
}
