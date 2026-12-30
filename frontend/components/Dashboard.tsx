'use client'

import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Pause, Play } from 'lucide-react'
import { api, session } from '@/lib/api'
import { valueMark, valueTitle } from '@/lib/provenance'
import { formatMoney } from '@/lib/money'
import { METRICS, buildComparables, getMetric } from '@/lib/metrics'
import { layoutPopulation, type Node } from '@/lib/population'
import PopulationField from './PopulationField'
import PlayerDossier from './PlayerDossier'
import PressFilter from './PressFilter'

interface DashboardProps {
  selectedPlayer?: any
  onSelectPlayer: (player: any) => void
  onFindClubs: (player: any) => void
  onCompare: (a: any, b: any) => void
}

/**
 * A quantile by linear interpolation between order statistics — the same
 * definition numpy and R use by default, so a figure here matches one computed
 * in the pipeline rather than differing by a rounding convention.
 *
 * The median is the right statistic here for a reason beyond robustness:
 * everything else in Kümü is rank-based. A percentile of 50 is the typical
 * player for the position, and the median index is exactly the index of the
 * player at that rank. The mean corresponds to nothing else on any screen.
 *
 * Expects xs already sorted ascending.
 */
const quantile = (xs: number[], q: number): number => {
  if (xs.length === 0) return 0
  const pos = (xs.length - 1) * q
  const lo = Math.floor(pos)
  const hi = Math.ceil(pos)
  return lo === hi ? xs[lo] : xs[lo] + (xs[hi] - xs[lo]) * (pos - lo)
}

const POSITIONS = ['GK', 'CB', 'LB', 'RB', 'CDM', 'CM', 'CAM', 'LW', 'RW', 'ST']
const TOUR_MS = 3600

const indexOf = (p: any): number => p.performanceIndex?.value ?? -1

const Dashboard: React.FC<DashboardProps> = ({ selectedPlayer, onSelectPlayer, onFindClubs, onCompare }) => {
  const [players, setPlayers] = useState<any[]>([])
  const [clubs, setClubs] = useState<number | null>(null)
  const [state, setState] = useState<'loading' | 'ready' | 'failed'>('loading')
  const [position, setPosition] = useState('')
  const [team, setTeam] = useState('')
  const [sort, setSort] = useState<'index' | 'value'>('index')
  const [rows, setRows] = useState(10)
  const [touring, setTouring] = useState(false)
  const [upright, setUpright] = useState(false)
  const [signedIn] = useState(() => Boolean(session.get()))
  const field = useRef<HTMLDivElement>(null)

  const load = useCallback(async () => {
    setState('loading')
    try {
      setPlayers(await api.players.getReference())
      setState('ready')
    } catch (e) {
      console.error('Error fetching dashboard data:', e)
      setState('failed')
      return
    }
    // Teams are a separate call; failing here should not blank the dashboard.
    try {
      const teams = await api.teams.getAll({ limit: 100 })
      setClubs((teams || []).filter((t: any) => t.teamType !== 'national').length)
    } catch (e) {
      console.error('Teams fetch failed:', e)
    }
  }, [])
  useEffect(() => { load() }, [load])

  const facts = useMemo(() => {
    // Only players who actually have an index or a value. One without is
    // absent from that figure, not a zero dragging it down.
    const idx = players.map(indexOf).filter((v) => v > 0).sort((a, b) => a - b)
    const valued = players.filter((p) => typeof p.marketValue === 'number' && p.marketValue > 0)
    return {
      indexed: idx.length,
      median: quantile(idx, 0.5), q1: quantile(idx, 0.25), q3: quantile(idx, 0.75),
      valued: valued.length,
      total: valued.reduce((s, p) => s + p.marketValue, 0),
    }
  }, [players])

  const nodes = useMemo(() => layoutPopulation(players), [players])
  const comparablesOf = useMemo(() => buildComparables(players), [players])
  const teams = useMemo(() => Array.from(new Set(players.map((p) => p.currentTeam))).filter(Boolean).sort(), [players])
  const ranked = useMemo(() => [...players].sort((a, b) => indexOf(b) - indexOf(a)), [players])

  // The selection may come from another screen as a slightly different object,
  // so it is resolved against this screen's own list.
  const current = useMemo(
    () => players.find((p) => String(p.id) === String(selectedPlayer?.id)) ?? ranked[0] ?? null,
    [players, selectedPlayer, ranked])
  const comparables = useMemo(() => (current ? comparablesOf(current, 5) : []), [current, comparablesOf])

  const matches = useCallback(
    (p: any) => (!position || p.position === position) && (!team || p.currentTeam === team),
    [position, team])
  const isActive = useCallback((n: Node) => matches(n.player), [matches])
  const visible = useMemo(() => {
    const list = players.filter(matches)
    return sort === 'index'
      ? list.sort((a, b) => indexOf(b) - indexOf(a))
      : list.sort((a, b) => (b.marketValue ?? 0) - (a.marketValue ?? 0))
  }, [players, matches, sort])

  const choose = useCallback((p: any) => { setTouring(false); onSelectPlayer(p) }, [onSelectPlayer])

  // The tour walks the ten best of whatever is filtered, and any choice ends it.
  const tour = useMemo(() => players.filter(matches).sort((a, b) => indexOf(b) - indexOf(a)).slice(0, 10), [players, matches])
  useEffect(() => {
    if (!touring || tour.length === 0) return
    const t = setTimeout(() => {
      const i = tour.findIndex((p) => p.id === current?.id)
      onSelectPlayer(tour[(i + 1) % tour.length])
    }, TOUR_MS)
    return () => clearTimeout(t)
  }, [touring, tour, current, onSelectPlayer])
  const startTour = () => {
    if (!touring && tour.length && !tour.some((p) => p.id === current?.id)) onSelectPlayer(tour[0])
    setTouring((v) => !v)
  }

  if (state === 'failed') {
    return (
      <div className="page">
        <h1 className="page-title">The players did not load</h1>
        <p className="page-lede">The data service did not answer. Your own data is not affected.</p>
        <button type="button" className="btn-primary mt-6" onClick={load}>Try again</button>
      </div>
    )
  }

  const ready = state === 'ready' && players.length > 0
  const history: any[] = current?.performance_history ?? []
  const peak = Math.max(1, ...history.map((h) => h.rating ?? 0))

  return (
    <div className="page">
      <h1 className="page-title">The reference population</h1>
      <p className="page-lede">
        Every index and percentile in Kümü is measured against these players. Each one stands
        where he touches the ball. Choose one to see who plays like him.
      </p>
      {signedIn && (
        <p className="mt-2 max-w-read text-sm text-desert-muted">
          Your own players are not counted here. Find them in Player matching and Comparison.
        </p>
      )}

      <dl className="mt-7 grid grid-cols-2 gap-x-8 gap-y-5 sm:grid-cols-3 lg:flex lg:flex-wrap lg:gap-x-14">
        {[
          { k: 'Players', v: ready ? String(players.length) : '—', n: ready ? `${facts.indexed} with an index` : '' },
          { k: 'Median index', v: ready ? facts.median.toFixed(1) : '—', n: ready ? `middle half ${facts.q1.toFixed(1)} to ${facts.q3.toFixed(1)}` : '' },
          { k: 'Combined value', v: ready ? `€${(facts.total / 1e9).toFixed(2)}B` : '—', n: ready ? `over ${facts.valued} players` : '', est: true },
          { k: 'Clubs to match', v: clubs === null ? '—' : String(clubs), n: 'as destinations' },
        ].map((f) => (
          <div key={f.k}>
            <dt className="label">{f.k}</dt>
            <dd className="figure mt-1">
              <span className={f.est ? 'is-estimated' : ''} title={f.est ? 'Estimated from league anchors. No observed transfer fee enters it.' : undefined}>{f.v}</span>
            </dd>
            <dd className="mt-1 text-sm text-desert-faint">{f.n}</dd>
          </div>
        ))}
      </dl>

      <div ref={field} className="mt-9 flex flex-wrap items-center gap-3 scroll-mt-20">
        <div className="seg max-sm:flex-nowrap max-sm:overflow-x-auto" role="group" aria-label="Filter by position">
          {['', ...POSITIONS].map((p) => (
            <button key={p || 'all'} type="button" className="seg-item" aria-pressed={position === p}
              onClick={() => { setPosition(p); setRows(10) }}>{p || 'All'}</button>
          ))}
        </div>
        <label className="sr-only" htmlFor="dash-team">National team</label>
        <select id="dash-team" value={team} onChange={(e) => { setTeam(e.target.value); setRows(10) }} className="h-11 px-3 text-sm">
          <option value="">All teams</option>
          {teams.map((t) => <option key={t} value={t}>{t}</option>)}
        </select>
        <button type="button" className="btn-quiet text-sm sm:ml-auto" aria-pressed={touring} onClick={startTour} disabled={!ready}>
          {touring ? <Pause className="h-4 w-4" aria-hidden /> : <Play className="h-4 w-4" aria-hidden />}
          {touring ? 'Pause' : 'Play the top ten'}
        </button>
      </div>

      <div className="mt-4 grid grid-cols-1 gap-5 xl:grid-cols-[minmax(0,1fr)_372px]">
        <div className="min-w-0">
          {ready ? (
            <PopulationField nodes={nodes} selectedId={current ? String(current.id) : null}
              comparables={comparables} isActive={isActive} onSelect={choose} onTurn={setUpright} />
          ) : (
            <div className="grid aspect-[3/2] w-full place-items-center rounded-xl bg-pitch text-desert-muted">Loading players…</div>
          )}

          <div className="mt-3 flex flex-wrap items-center gap-x-6 gap-y-1.5 text-[13px] text-desert-muted">
            <span className="inline-flex items-center gap-2"><i className="h-3 w-3 rounded-full bg-desert-clay" aria-hidden />Selected</span>
            <span className="inline-flex items-center gap-2"><i className="h-3 w-3 rounded-full bg-oasis" aria-hidden />Closest output</span>
            <span className="inline-flex items-center gap-1.5">
              <i className="h-1.5 w-1.5 rounded-full bg-[#7C674C]" aria-hidden /><i className="h-2 w-2 rounded-full bg-[#A98F6D]" aria-hidden /><i className="h-3 w-3 rounded-full bg-desert-sand" aria-hidden />
              <span className="ml-1">Higher index</span>
            </span>
            <span className="inline-flex items-center gap-2"><i className="h-3 w-4 bg-desert-clay/35" aria-hidden />Where he touches the ball</span>
            <span className="text-desert-faint">Attacking {upright ? 'up the page' : 'left to right'}. Goalkeepers have no touch data and wait in their box.</span>
          </div>

          {current && (
            <section className="mt-7">
              <h2 className="m-0 text-lg">{current.name}, match by match</h2>
              <p className="mt-1 text-sm text-desert-muted">Rating in each appearance, in order. The best outings can pass 100.</p>
              {history.length === 0 ? (
                <p className="mt-2 text-sm text-desert-muted">No match ratings in the source.</p>
              ) : (
                <ol className="mt-4 flex max-w-3xl gap-2 sm:gap-3">
                  {history.map((h, i) => (
                    <li key={i} className="min-w-0 flex-1 text-center">
                      <span className="flex h-44 flex-col items-center justify-end border-b border-desert-edge">
                        <span className="tabular text-sm font-semibold">{h.rating != null ? (h.rating * 10).toFixed(0) : '—'}</span>
                        <span className="mt-1 block w-full max-w-[52px] rounded-t-[4px] bg-desert-claydeep transition-[height] duration-500"
                          style={{ height: Math.round(((h.rating ?? 0) / peak) * 145) }} />
                      </span>
                      <span className="mt-1.5 block text-[13px] text-desert-muted"><span className="max-sm:sr-only">Match </span>{i + 1}</span>
                      {h.goals > 0 && <span className="block text-[13px] leading-snug text-desert-faint">{h.goals} goal{h.goals > 1 ? 's' : ''}</span>}
                      {h.assists > 0 && <span className="block text-[13px] leading-snug text-desert-faint">{h.assists} assist{h.assists > 1 ? 's' : ''}</span>}
                    </li>
                  ))}
                </ol>
              )}
            </section>
          )}
        </div>

        {current && ready && (
          <PlayerDossier player={current} players={players} comparables={comparables}
            onSelect={choose} onFindClubs={onFindClubs} onCompare={onCompare} />
        )}
      </div>

      <section className="section">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <h2 className="m-0 text-2xl">{position ? `Best ${position}s` : 'Best players'}{team ? `, ${team}` : ''}</h2>
            {!position && (
              <p className="mt-1.5 max-w-read text-sm text-desert-muted">
                A striker and a centre back do different jobs. Pick a position above to compare like with like.
              </p>
            )}
          </div>
          <div className="seg" role="group" aria-label="Sort players">
            <button type="button" className="seg-item" aria-pressed={sort === 'index'} onClick={() => setSort('index')}>By index</button>
            <button type="button" className="seg-item" aria-pressed={sort === 'value'} onClick={() => setSort('value')}>By value</button>
          </div>
        </div>
        <div className="relative mt-5 overflow-x-auto">
          <table className="data-table">
            <thead>
              <tr>
                <th scope="col" className="w-10 text-right">Rank</th>
                <th scope="col" className="text-left">Player</th>
                <th scope="col" className="text-left">Position</th>
                <th scope="col" className="hidden text-left md:table-cell">Team</th>
                {METRICS.filter((m) => ['Goals', 'Key passes', 'Tackles'].includes(m.label)).map((m) => (
                  <th key={m.label} scope="col" className="hidden text-right lg:table-cell">{m.label} per 90</th>
                ))}
                <th scope="col" className="text-right">Index</th>
                <th scope="col" className="text-right">Value</th>
              </tr>
            </thead>
            <tbody>
              {visible.slice(0, rows).map((p, i) => (
                <tr key={p.id} className={p.id === current?.id ? 'bg-desert-panel' : ''}>
                  <td className="text-right tabular text-desert-faint">{i + 1}</td>
                  <td>
                    <button type="button" className="text-left font-semibold hover:text-desert-clay"
                      onClick={() => { choose(p); field.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }) }}>
                      {p.name}
                    </button>
                  </td>
                  <td className="text-desert-muted">{p.position}</td>
                  <td className="hidden text-desert-muted md:table-cell">{p.currentTeam}</td>
                  {METRICS.filter((m) => ['Goals', 'Key passes', 'Tackles'].includes(m.label)).map((m) => {
                    const v = getMetric(p, m.path)
                    return <td key={m.label} className="hidden text-right text-desert-muted lg:table-cell">{v === null ? '—' : m.fmt(v)}</td>
                  })}
                  <td className="text-right font-semibold">{indexOf(p) > 0 ? indexOf(p).toFixed(1) : '—'}</td>
                  <td className="text-right"><span className={valueMark(p)} title={valueTitle(p)}>{formatMoney(p.marketValue)}</span></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {ready && visible.length === 0 && (
          <p className="mt-4 text-desert-muted">
            {team} has no {position} in this population.{' '}
            <button type="button" className="link" onClick={() => { setPosition(''); setTeam('') }}>Clear the filters</button>
          </p>
        )}
        {visible.length > rows && (
          <button type="button" className="btn-quiet mt-4" onClick={() => setRows((r) => r + 20)}>
            Show more ({visible.length - rows} left)
          </button>
        )}
      </section>

      <PressFilter players={players} onSelectPlayer={(p) => {
        choose(p); field.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
      }} />
    </div>
  )
}

export default Dashboard
