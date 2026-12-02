import { useState } from 'react'
import { api, useApi } from '../api'
import { Empty, ErrorBox, Loading, Section } from '../components/ui'
import SignalCard from '../components/SignalCard'

export default function Signals() {
  const [filter, setFilter] = useState('')
  const { data, error, loading, reload } = useApi(`/signals?limit=400${filter ? `&decision=${filter}` : ''}`, { deps: [filter] })
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState(null)
  async function scan() {
    setBusy(true); setMsg(null)
    try { const r = await api('/scan', { method: 'POST' }); setMsg(`Scan complete: ${r.signals} setups, ${r.approved} approved.`); reload() }
    catch (e) { setMsg(e.message) } finally { setBusy(false) }
  }
  const byDate = {}
  for (const s of data || []) (byDate[s.date] ||= []).push(s)
  return (
    <div className="space-y-4">
      <Section title="Signal feed" right={
        <div className="flex flex-wrap gap-2">
          {[['', 'All'], ['APPROVED', 'Approved'], ['BLOCKED', 'Blocked']].map(([v, l]) => (
            <button key={v} className={filter === v ? 'btn-primary' : 'btn-ghost'} onClick={() => setFilter(v)}>{l}</button>
          ))}
          <button className="btn-ghost" disabled={busy} onClick={scan}>{busy ? 'Scanning…' : 'Scan now'}</button>
        </div>}>
        <p className="text-sm text-slate-600 dark:text-slate-400">
          Every setup a strategy finds is listed with the reasoning behind it. Only setups from validated strategies that clear the
          expected-value, reward/risk and confidence thresholds <i>and</i> every risk limit are approved.
        </p>
        {msg && <div className="mt-2 text-sm">{msg}</div>}
      </Section>
      {loading ? <Loading /> : error ? <ErrorBox error={error} /> : Object.keys(byDate).length === 0 ? <Empty>No signals yet.</Empty> :
        Object.entries(byDate).map(([d, list]) => (
          <Section key={d} title={`${d} · ${list.length} setup(s), ${list.filter((x) => x.decision === 'APPROVED').length} approved`}>
            <div className="space-y-3">{list.map((s) => <SignalCard key={s.id} s={s} compact={s.decision !== 'APPROVED'} />)}</div>
          </Section>
        ))}
    </div>
  )
}
