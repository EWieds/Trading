import { useCallback, useEffect, useState } from 'react'

export async function api(path, opts = {}) {
  const init = { method: opts.method || 'GET', headers: { 'Content-Type': 'application/json' } }
  if (opts.body !== undefined) init.body = JSON.stringify(opts.body)
  const r = await fetch('/api' + path, init)
  let j = null
  try { j = await r.json() } catch { j = null }
  if (!r.ok) {
    const msg = (j && (j.detail || j.error)) || r.statusText
    const err = new Error(typeof msg === 'string' ? msg : JSON.stringify(msg))
    err.payload = j
    throw err
  }
  return j
}

export function useApi(path, { interval = 0, deps = [] } = {}) {
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const [loading, setLoading] = useState(true)
  const load = useCallback(async () => {
    try { setData(await api(path)); setError(null) } catch (e) { setError(e.message) } finally { setLoading(false) }
  }, [path])
  useEffect(() => {
    load()
    if (!interval) return
    const t = setInterval(load, interval)
    return () => clearInterval(t)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [load, interval, ...deps])
  return { data, error, loading, reload: load }
}

export const fmt = {
  money: (v, d = 0) => v == null || isNaN(v) ? '—' : v.toLocaleString(undefined, { style: 'currency', currency: 'USD', maximumFractionDigits: d, minimumFractionDigits: d }),
  pct: (v, d = 1) => v == null || isNaN(v) ? '—' : `${(v * 100).toFixed(d)}%`,
  r: (v, d = 2) => v == null || isNaN(v) ? '—' : `${v >= 0 ? '+' : ''}${Number(v).toFixed(d)}R`,
  num: (v, d = 2) => v == null || isNaN(v) ? '—' : Number(v).toFixed(d),
  px: (v) => v == null || isNaN(v) ? '—' : Number(v).toFixed(2),
}
