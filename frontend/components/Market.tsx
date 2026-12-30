'use client'
import React, { useEffect, useMemo, useState } from 'react'
import { Star, Search, Wallet, X, ArrowUpRight, ArrowDownRight } from 'lucide-react'
import {
  LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, ReferenceDot,
} from 'recharts'
import { api } from '@/lib/api'
import { formatMoney, formatSignedMoney, moneyDirection } from '@/lib/money'

const WATCHLIST_KEY = 'kumu_watchlist'
const PORTFOLIO_KEY = 'kumu_portfolio_v2'
const STARTING_CASH = 500_000_000

/**
 * Positions are ANCHORED to a point in the player's price series
 * (entry_match + entry_price), and P&L is always measured against the series'
 * current tip. Today the tip is the last played match, so this behaves as
 * backtesting. When live data starts arriving the tip advances on its own and
 * P&L updates with no changes here — same model, both modes.
 */
type Holding = {
  player_id: number
  name: string
  shares: number
  entry_match: number
  entry_price: number
}

type Row = {
  player_id: number; name: string; position: string; team: string; nationality: string
  current_price: number; opening_price: number; total_change_pct: number
  last_change_pct: number; high: number; low: number; volatility: number; matches: number
}

const money = formatMoney
const pct = (v: number) => `${v > 0 ? '+' : ''}${v.toFixed(1)}%`

const load = <T,>(key: string, fallback: T): T => {
  try {
    const raw = typeof window !== 'undefined' ? window.localStorage.getItem(key) : null
    return raw ? (JSON.parse(raw) as T) : fallback
  } catch { return fallback }
}
const save = (key: string, value: unknown) => {
  try { window.localStorage.setItem(key, JSON.stringify(value)) } catch { /* noop */ }
}

const Market: React.FC = () => {
  const [rows, setRows] = useState<Row[]>([])
  const [summary, setSummary] = useState<any>(null)
  const [loading, setLoading] = useState(true)
  const [search, setSearch] = useState('')
  const [position, setPosition] = useState('')
  const [sort, setSort] = useState('change')
  const [order, setOrder] = useState('desc')
  const [tab, setTab] = useState<'market' | 'watchlist' | 'portfolio'>('market')

  const [watchlist, setWatchlist] = useState<number[]>([])
  const [portfolio, setPortfolio] = useState<Holding[]>([])
  const [cash, setCash] = useState<number>(STARTING_CASH)

  const [selected, setSelected] = useState<any>(null)
  const [detailLoading, setDetailLoading] = useState(false)
  const [entryMatch, setEntryMatch] = useState<number | null>(null)

  useEffect(() => {
    setWatchlist(load<number[]>(WATCHLIST_KEY, []))
    const saved = load<{ holdings: Holding[]; cash: number }>(PORTFOLIO_KEY, {
      holdings: [], cash: STARTING_CASH,
    })
    setPortfolio(saved.holdings || [])
    setCash(typeof saved.cash === 'number' ? saved.cash : STARTING_CASH)
  }, [])

  useEffect(() => {
    const run = async () => {
      try {
        setLoading(true)
        const [list, sum] = await Promise.all([
          api.market.list({ sort, order, position: position || undefined, search: search || undefined, limit: 300 }),
          api.market.summary(),
        ])
        setRows(list || [])
        setSummary(sum)
      } catch (e) {
        console.error('Market load failed:', e)
      } finally { setLoading(false) }
    }
    const t = setTimeout(run, search ? 300 : 0)
    return () => clearTimeout(t)
  }, [sort, order, position, search])

  const toggleWatch = (id: number) => {
    const next = watchlist.includes(id) ? watchlist.filter((w) => w !== id) : [...watchlist, id]
    setWatchlist(next); save(WATCHLIST_KEY, next)
  }

  const persist = (holdings: Holding[], newCash: number) => {
    setPortfolio(holdings); setCash(newCash)
    save(PORTFOLIO_KEY, { holdings, cash: newCash })
  }

  const openDetail = async (id: number) => {
    try {
      setDetailLoading(true); setSelected(null); setEntryMatch(null)
      const data = await api.market.detail(id)
      setSelected(data)
      setEntryMatch(data.series?.length ? data.series[0].match : null)
    } catch (e) {
      console.error('Detail failed:', e)
    } finally { setDetailLoading(false) }
  }

  const buyAtEntry = () => {
    if (!selected || entryMatch == null) return
    const point = (selected.series || []).find((s: any) => s.match === entryMatch)
    if (!point) return
    const cost = point.price
    if (cash < cost) return

    const existing = portfolio.find((h) => h.player_id === selected.player_id)
    const holdings = existing
      ? portfolio.map((h) => h.player_id === selected.player_id
          ? {
              ...h,
              shares: h.shares + 1,
              entry_price: (h.entry_price * h.shares + cost) / (h.shares + 1),
              entry_match: h.entry_match,
            }
          : h)
      : [...portfolio, {
          player_id: selected.player_id, name: selected.name,
          shares: 1, entry_match: entryMatch, entry_price: cost,
        }]
    persist(holdings, cash - cost)
  }

  const sellOne = (playerId: number, currentPrice: number) => {
    const existing = portfolio.find((h) => h.player_id === playerId)
    if (!existing) return
    const holdings = existing.shares > 1
      ? portfolio.map((h) => h.player_id === playerId ? { ...h, shares: h.shares - 1 } : h)
      : portfolio.filter((h) => h.player_id !== playerId)
    persist(holdings, cash + currentPrice)
  }

  const priceById = useMemo(() => {
    const m: Record<number, Row> = {}
    rows.forEach((r) => (m[r.player_id] = r))
    return m
  }, [rows])

  // Last known price for every player ever loaded, kept across filters. The
  // market list is fetched WITH the active search/position filter, so `rows`
  // shrinks as you filter, and a holding that dropped out used to fall back to
  // its entry price - turning its P&L to zero while you typed. The cache never
  // forgets a price it has seen, so the portfolio total stays put.
  const priceCache = React.useRef<Record<number, number>>({})
  rows.forEach((r) => { priceCache.current[r.player_id] = r.current_price })

  // Current value uses the series tip (today: last match; live: latest match).
  const holdingsValue = portfolio.reduce(
    (s, h) => s + (priceCache.current[h.player_id] ?? h.entry_price) * h.shares, 0)
  const invested = portfolio.reduce((s, h) => s + h.entry_price * h.shares, 0)
  const pnl = holdingsValue - invested
  const pnlPct = invested > 0 ? (pnl / invested) * 100 : 0

  const visible = useMemo(() => {
    if (tab === 'watchlist') return rows.filter((r) => watchlist.includes(r.player_id))
    if (tab === 'portfolio') return rows.filter((r) => portfolio.some((h) => h.player_id === r.player_id))
    return rows
  }, [rows, tab, watchlist, portfolio])

  const Delta: React.FC<{ value: number }> = ({ value }) => (
    <span className={`inline-flex items-center gap-1 font-medium ${
      value > 0 ? 'text-gain' : value < 0 ? 'text-loss' : 'text-desert-faint'}`}>
      {value > 0 ? <ArrowUpRight className="w-3 h-3" /> : value < 0 ? <ArrowDownRight className="w-3 h-3" /> : null}
      {pct(value)}
    </span>
  )

  const entryPoint = selected?.series?.find((s: any) => s.match === entryMatch)
  const projectedPnl = entryPoint && selected
    ? ((selected.current_price - entryPoint.price) / entryPoint.price) * 100 : 0

  return (
    <div className="page">
      <div className="mb-8">
        <h1 className="page-title">Market</h1>
        <p className="page-lede">
          Prices derived from match-by-match performance against positional peers.
          <span className="text-desert-faint"> Analytical construct, not observed transfer data.</span>
        </p>
      </div>

      {summary && (
        <div className="mb-8 grid grid-cols-2 gap-6 lg:flex lg:gap-14">
          <div>
            <div className="figure">{summary.listed_players}</div>
            <div className="label mt-1">Listed players</div>
          </div>
          <div>
            {/* Every price in this sum is Kumü's own derivation, so the total
                carries the same mark each component value does. */}
            <div className="figure is-estimated">€{(summary.total_market_cap / 1e9).toFixed(2)}B</div>
            <div className="label mt-1">Market cap</div>
          </div>
          <div>
            <div className="figure">{summary.risers}</div>
            <div className="label mt-1">Risers</div>
          </div>
          <div>
            <div className="figure">{summary.fallers}</div>
            <div className="label mt-1">Fallers</div>
          </div>
        </div>
      )}

      {portfolio.length > 0 && (
        <div className="mb-6 flex rounded-xl bg-desert-surface p-4 flex-wrap items-center gap-6">
          <div className="flex items-center gap-2 text-desert-muted font-medium">
            <Wallet className="w-4 h-4" /> Portfolio
          </div>
          <div><span className="text-sm text-desert-muted">Cash </span><span className="font-semibold">{money(cash)}</span></div>
          <div><span className="text-sm text-desert-muted">Holdings </span><span className="font-semibold">{money(holdingsValue)}</span></div>
          <div>
            <span className="text-sm text-desert-muted">P&amp;L </span>
            <span className={`font-semibold ${
              moneyDirection(pnl) === 'flat' ? 'text-desert-sand'
                : moneyDirection(pnl) === 'up' ? 'text-gain' : 'text-loss'}`}>
              {formatSignedMoney(pnl)} ({pct(pnlPct)})
            </span>
          </div>
        </div>
      )}

      <div className="mb-6">
        <div className="mb-4 flex flex-wrap items-center gap-3">
          <div className="seg" role="group" aria-label="Which players">
            {(['market', 'watchlist', 'portfolio'] as const).map((t) => (
              <button key={t} type="button" onClick={() => setTab(t)} aria-pressed={tab === t} className="seg-item">
                {{ market: 'All players', watchlist: 'Watchlist', portfolio: 'Portfolio' }[t]}
                {t === 'watchlist' && watchlist.length > 0 && ` (${watchlist.length})`}
                {t === 'portfolio' && portfolio.length > 0 && ` (${portfolio.length})`}
              </button>
            ))}
          </div>
          <div className="flex-1" />
          <div className="relative">
            <Search className="w-4 h-4 text-desert-faint absolute left-3 top-1/2 -translate-y-1/2" />
            <input value={search} onChange={(e) => setSearch(e.target.value)}
              placeholder="Search player"
              aria-label="Search a player in the market" className="h-11 w-52 pl-9 pr-3 text-sm" />
          </div>
          <select value={position} onChange={(e) => setPosition(e.target.value)}
            className="h-11 px-3 text-sm">
            <option value="">All positions</option>
            {['GK','CB','RB','LB','CDM','CM','CAM','RW','LW','ST'].map((p) => (
              <option key={p} value={p}>{p}</option>))}
          </select>
          <select value={`${sort}:${order}`}
            onChange={(e) => { const [s, o] = e.target.value.split(':'); setSort(s); setOrder(o) }}
            className="h-11 px-3 text-sm">
            <option value="change:desc">Top gainers</option>
            <option value="change:asc">Top fallers</option>
            <option value="price:desc">Highest price</option>
            <option value="price:asc">Lowest price</option>
            <option value="volatility:desc">Most volatile</option>
            <option value="name:asc">Name A–Z</option>
          </select>
        </div>

        {loading ? (
          <div className="p-8 text-center text-desert-faint">Loading market…</div>
        ) : visible.length === 0 ? (
          <div className="p-8 text-center text-desert-faint">
            {tab === 'watchlist' ? 'Nobody on your watchlist yet. Star a player to follow him.'
              : tab === 'portfolio' ? 'No positions yet. Open a player and pick the match you would have bought at.'
              : 'No players match these filters.'}
          </div>
        ) : (
          <div className="relative overflow-x-auto">
            <table className="data-table tabular">
              <thead>
                <tr>
                  <th className="text-left w-8"></th>
                  <th className="text-left">Player</th>
                  <th className="text-left">Position</th>
                  <th className="text-right">Price</th>
                  <th className="text-right">Since first match</th>
                  <th className="text-right">Last match</th>
                  <th className="text-right">Volatility</th>
                  <th className="text-right"><span className="sr-only">Actions</span></th>
                </tr>
              </thead>
              <tbody>
                {visible.map((r) => {
                  const held = portfolio.find((h) => h.player_id === r.player_id)
                  const posPnl = held ? ((r.current_price - held.entry_price) / held.entry_price) * 100 : 0
                  return (
                    <tr key={r.player_id}>
                      <td>
                        <button type="button" onClick={() => toggleWatch(r.player_id)} aria-pressed={watchlist.includes(r.player_id)} aria-label={`Watch ${r.name}`} className="grid h-9 w-9 place-items-center rounded-md hover:bg-desert-panel">
                          <Star className={`w-4 h-4 ${
                            watchlist.includes(r.player_id) ? 'text-desert-clay fill-desert-clay' : 'text-desert-faint'}`} />
                        </button>
                      </td>
                      <td>
                        <button onClick={() => openDetail(r.player_id)} className="text-left">
                          <div className="font-semibold text-desert-sand hover:text-desert-clay">{r.name}</div>
                          <div className="text-[13px] text-desert-faint">
                            {r.team}
                            {held && (
                              <>, {held.shares} @ M{held.entry_match} {money(held.entry_price)}{' '}
                                <span className={posPnl >= 0 ? 'text-gain' : 'text-loss'}>
                                  ({pct(posPnl)})
                                </span>
                              </>
                            )}
                          </div>
                        </button>
                      </td>
                      <td className="text-desert-muted">{r.position}</td>
                      <td className="text-right font-semibold"><span className="is-estimated">{money(r.current_price)}</span></td>
                      <td className="text-right"><Delta value={r.total_change_pct} /></td>
                      <td className="text-right"><Delta value={r.last_change_pct} /></td>
                      <td className="text-right text-desert-faint">{r.volatility.toFixed(1)}</td>
                      <td className="text-right whitespace-nowrap">
                        <button onClick={() => openDetail(r.player_id)}
                          className="btn-quiet !min-h-[36px] mr-2 !px-3 text-sm">Trade</button>
                        <button onClick={() => sellOne(r.player_id, r.current_price)} disabled={!held}
                          className="btn-quiet !min-h-[36px] !px-3 text-sm">Sell</button>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {(selected || detailLoading) && (
        <div className="fixed inset-0 bg-black/60 flex items-center justify-center p-4 z-50"
          onClick={() => setSelected(null)}>
          <div className="rounded-xl bg-desert-surface max-w-3xl w-full p-6 max-h-[90vh] overflow-y-auto"
            onClick={(e) => e.stopPropagation()}>
            {detailLoading || !selected ? (
              <p className="text-desert-faint">Loading…</p>
            ) : (
              <>
                <div className="flex items-start justify-between mb-4">
                  <div>
                    <h3 className="text-xl font-bold text-desert-sand">{selected.name}</h3>
                    <p className="text-sm text-desert-muted">
                      {selected.position}, {selected.team}. {selected.matches} matches
                    </p>
                  </div>
                  <button type="button" aria-label="Close" className="grid h-11 w-11 shrink-0 place-items-center rounded-md hover:bg-desert-panel" onClick={() => setSelected(null)}><X className="w-5 h-5 text-desert-faint" /></button>
                </div>

                <div className="flex flex-wrap gap-6 mb-4">
                  <div>
                    <div className="text-2xl font-bold is-estimated">{money(selected.current_price)}</div>
                    <div className="text-sm text-desert-muted">Latest</div>
                  </div>
                  <div>
                    <div className={`text-2xl font-bold ${
                      selected.total_change_pct >= 0 ? 'text-gain' : 'text-loss'}`}>
                      {pct(selected.total_change_pct)}
                    </div>
                    <div className="text-sm text-desert-muted">Since first match</div>
                  </div>
                  <div>
                    <div className="text-lg font-semibold">{money(selected.high)} / {money(selected.low)}</div>
                    <div className="text-sm text-desert-muted">High / Low</div>
                  </div>
                </div>

                <ResponsiveContainer width="100%" height={200}>
                  <LineChart
                    data={(selected.series || []).map((s: any) => ({
                      label: `M${s.match}`, match: s.match,
                      price: s.price / 1_000_000, change: s.change_pct,
                      goals: s.goals, assists: s.assists,
                    }))}
                    margin={{ top: 10, right: 10, bottom: 5, left: 0 }}>
                    <CartesianGrid stroke="#3A2D20" vertical={false} />
                    <XAxis dataKey="label" tick={{ fontSize: 12, fill: '#C9B79F' }} stroke="#3A2D20" />
                    <YAxis tick={{ fontSize: 12, fill: '#C9B79F' }} stroke="#3A2D20" domain={['dataMin - 3', 'dataMax + 3']}
                      tickFormatter={(v) => `€${v.toFixed(0)}M`} />
                    <Tooltip content={({ active, payload, label }: any) => {
                      if (!active || !payload?.length) return null
                      const d = payload[0].payload
                      return (
                        <div className="bg-desert-surface border border-desert-hair rounded-md shadow-sm text-[13px] text-desert-sand">
                          <p className="font-medium">Match {String(label).replace('M', '')}</p>
                          <p className="text-desert-clay">€{d.price.toFixed(1)}M ({pct(d.change)})</p>
                          {(d.goals > 0 || d.assists > 0) && (
                            <p className="text-desert-muted">{d.goals}g, {d.assists}a</p>)}
                        </div>
                      )
                    }} />
                    <Line type="monotone" dataKey="price" stroke="#D9743A" strokeWidth={2} dot={{ r: 3 }} />
                    {entryPoint && (
                      <ReferenceDot x={`M${entryPoint.match}`} y={entryPoint.price / 1_000_000}
                        r={6} fill="#5E9BD8" stroke="#17110B" strokeWidth={2} />
                    )}
                  </LineChart>
                </ResponsiveContainer>

                <div className="mt-4 border-t border-desert-hair pt-4">
                  <div className="text-sm font-medium text-desert-sand mb-2">
                    Entry point
                    <span className="font-normal text-desert-faint">
                      {' '}Pick the match you would have bought at
                    </span>
                  </div>
                  <div className="flex flex-wrap gap-2 mb-3">
                    {(selected.series || []).map((s: any) => (
                      <button key={s.match} onClick={() => setEntryMatch(s.match)}
                        className={`min-h-[36px] rounded-md border px-2.5 text-[13px] ${
                          entryMatch === s.match
                            ? 'border-oasis bg-desert-panel font-semibold text-desert-sand'
                            : 'border-desert-hair text-desert-muted hover:border-desert-edge'}`}>
                        M{s.match} · {money(s.price)}
                      </button>
                    ))}
                  </div>

                  {entryPoint && (
                    <div className="flex flex-wrap items-center gap-4 text-sm">
                      <span className="text-desert-muted">
                        Entry <span className="is-estimated">{money(entryPoint.price)}</span> → latest <span className="is-estimated">{money(selected.current_price)}</span>
                      </span>
                      <span className={`font-semibold ${projectedPnl >= 0 ? 'text-gain' : 'text-loss'}`}>
                        {pct(projectedPnl)}
                      </span>
                      <div className="flex-1" />
                      <button onClick={buyAtEntry} disabled={cash < entryPoint.price}
                        className="btn-primary">
                        Buy at M{entryPoint.match}
                      </button>
                      <button onClick={() => sellOne(selected.player_id, selected.current_price)}
                        disabled={!portfolio.some((h) => h.player_id === selected.player_id)}
                        className="btn-quiet">
                        Sell one
                      </button>
                    </div>
                  )}
                </div>
              </>
            )}
          </div>
        </div>
      )}
    </div>
  )
}

export default Market
