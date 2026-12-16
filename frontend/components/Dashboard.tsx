'use client'

import React, { useState, useEffect, useRef } from 'react'
import { api } from '@/lib/api'
import { valueMark, valueTitle, money } from '@/lib/provenance'
import PressFilter from './PressFilter'

interface DashboardProps {
  setActiveView?: (view: string) => void
}

/**
 * A quantile by linear interpolation between order statistics — the same
 * definition numpy and R use by default, so a figure here matches one computed
 * in the pipeline rather than differing by a rounding convention.
 *
 * The median is the right statistic here for a reason beyond robustness:
 * everything else in Kumü is rank-based. A percentile of 50 is the typical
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

// Deterministic match-volume bars for the timeline (illustrative shape, no RNG).
const TL_BARS = Array.from({ length: 40 }, (_, i) => 18 + Math.round(32 * Math.abs(Math.sin(i * 0.6))))

const Dashboard: React.FC<DashboardProps> = ({ setActiveView }) => {
  const [stats, setStats] = useState({
    totalPlayers: 0,
    totalTeams: 0,
    medianIndex: 0,
    q1Index: 0,
    q3Index: 0,
    indexedPlayers: 0,
    totalMarketValue: 0,
    valuedPlayers: 0,
    topPerformers: [] as any[],
    topValued: [] as any[],
    activeMatches: 0,
    avgMatchScore: 0,
    recentActivity: []
  })

  // Timeline scrubber (illustrative). Drag to move the read head over time.
  const [scrub, setScrub] = useState(0.72)
  const dragging = useRef(false)
  const tlRef = useRef<HTMLDivElement>(null)
  const setFromX = (clientX: number) => {
    const el = tlRef.current
    if (!el) return
    const r = el.getBoundingClientRect()
    setScrub(Math.max(0, Math.min(1, (clientX - r.left) / r.width)))
  }
  const scrubDay = 1 + Math.round(scrub * 28)
  const scrubHour = (8 + Math.round(scrub * 14)) % 24
  const scrubLabel = `${scrubDay} Oct · ${String(scrubHour).padStart(2, '0')}:${String(Math.round(scrub * 59)).padStart(2, '0')}`

  useEffect(() => {
    fetchDashboardData()
  }, [])

  const fetchDashboardData = async () => {
    try {
      // Fetch actual data from API (pipeline-produced players)
      const players = await api.players.getAll({ limit: 500 })
      const withIndex = players.filter((p: any) => p.performanceIndex?.value)
      const topPerformers = [...withIndex]
        .sort((a: any, b: any) => b.performanceIndex.value - a.performanceIndex.value)
        .slice(0, 5)
      const topValued = [...players]
        .sort((a: any, b: any) => (b.marketValue || 0) - (a.marketValue || 0))
        .slice(0, 3)
      // A player without a valuation is not worth zero, he is absent from the
      // sum. Counting him in understated the total and claimed a population it
      // did not cover.
      const valued = players.filter((p: any) => typeof p.marketValue === 'number' && p.marketValue > 0)
      const totalMarketValue = valued.reduce((s: number, p: any) => s + p.marketValue, 0)
      const valuedPlayers = valued.length
      // Only players who actually have an index. A player without one is absent
      // from this distribution, not a zero dragging every summary down.
      const indexes = withIndex
        .map((p: any) => p.performanceIndex.value as number)
        .sort((a: number, b: number) => a - b)
      const medianIndex = quantile(indexes, 0.5)
      const q1Index = quantile(indexes, 0.25)
      const q3Index = quantile(indexes, 0.75)

      // Teams are a separate call; failing here should not blank the dashboard.
      let totalTeams = 0
      try {
        const teams = await api.teams.getAll({ limit: 100 })
        totalTeams = (teams || []).filter((t: any) => t.teamType !== 'national').length
      } catch (e) {
        console.error('Teams fetch failed:', e)
      }

      setStats(prev => ({
        ...prev,
        totalPlayers: players.length,
        totalTeams,
        medianIndex,
        q1Index,
        q3Index,
        indexedPlayers: indexes.length,
        totalMarketValue,
        valuedPlayers,
        topPerformers,
        topValued,
      }))
    } catch (error) {
      console.error('Error fetching dashboard data:', error)
    }
  }

  const coverage = stats.totalPlayers
    ? Math.round((stats.indexedPlayers / stats.totalPlayers) * 100)
    : 0

  const statCards: Array<{ title: string; value: string; note?: string; estimated?: boolean }> = [
    { title: 'Players', value: stats.totalPlayers ? stats.totalPlayers.toString() : '—' },
    { title: 'Clubs', value: stats.totalTeams ? stats.totalTeams.toString() : '—' },
    {
      title: 'Indexed',
      value: stats.totalPlayers ? stats.indexedPlayers.toString() : '—',
      note: stats.totalPlayers ? `of ${stats.totalPlayers} · ${coverage}% coverage` : undefined,
    },
    {
      title: 'Median index',
      value: stats.indexedPlayers ? stats.medianIndex.toFixed(1) : '—',
      note: stats.indexedPlayers
        ? `middle half ${stats.q1Index.toFixed(1)}–${stats.q3Index.toFixed(1)}`
        : undefined,
    },
    {
      title: 'Combined value',
      value: stats.valuedPlayers ? `€${(stats.totalMarketValue / 1_000_000_000).toFixed(2)}B` : '—',
      note: stats.valuedPlayers && stats.totalPlayers && stats.valuedPlayers < stats.totalPlayers
        ? `over ${stats.valuedPlayers} of ${stats.totalPlayers}`
        : undefined,
      estimated: true,
    },
  ]

  const GAUGE = 251
  const gaugeVal = 84
  const factors = [
    { label: 'Tactical', v: 88, w: 88, color: 'var(--g-hi, #3fd071)' },
    { label: 'Performance', v: 81, w: 81, color: '#1f8a3f' },
    { label: 'Growth', v: 76, w: 76, color: '#1f8a3f' },
  ]
  const trail = [
    { t: 'Floor vs. rival ceiling', s: 'floor 72 > ceiling 68 · strict lead' },
    { t: 'Derived style → matcher', s: 'progression + duels · similarity 0.83' },
    { t: 'League strength', s: 'Primera B (CL) → adjustment −0.12' },
    { t: 'Market anchors CL/AU', s: 'band €0.9M–€1.4M' },
  ]

  return (
    <div className="min-h-screen bg-desert-bg text-desert-sand">
      <div className="mx-auto max-w-[1600px] px-4 py-8 sm:px-6 lg:px-8">
        <div className="grid grid-cols-1 gap-6 xl:grid-cols-[minmax(0,1fr)_340px]">

          {/* ===================== MAIN COLUMN ===================== */}
          <div className="flex min-w-0 flex-col gap-7">

            {/* masthead */}
            <div>
              <div className="mb-2 font-label text-[11px] uppercase tracking-[0.14em] text-desert-clay">
                Dashboard · the reference population
              </div>
              <h1 className="m-0 font-display text-3xl leading-none text-desert-sand md:text-4xl">
                Reference population
              </h1>
              <p className="mt-3 max-w-read text-desert-muted">
                What every index and percentile in Kümü is measured against. Combined value is{' '}
                <span className="is-estimated">estimated</span>; no observed transfer fee enters it.
              </p>
            </div>

            {/* KPI row — real figures */}
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 2xl:grid-cols-5">
              {statCards.map((stat, index) => (
                <div key={index}
                  className="flex flex-col gap-2 rounded-[10px] border border-desert-hair bg-desert-surface p-3.5">
                  <div className="font-label text-[11px] uppercase tracking-[0.1em] text-desert-muted">
                    {stat.title}
                  </div>
                  <div className={`font-display text-[26px] leading-none tabular ${stat.estimated ? 'is-estimated' : ''}`}
                    title={stat.estimated ? 'Estimated from league anchors — no observed fee' : undefined}>
                    {stat.value}
                  </div>
                  {stat.note && <div className="tabular text-[11.5px] text-desert-muted">{stat.note}</div>}
                </div>
              ))}
            </div>

            {/* Comparables network — illustrative preview with timeline */}
            <div className="overflow-hidden rounded-[10px] border border-desert-hair bg-desert-surface">
              <div className="flex flex-wrap items-center gap-3 border-b border-desert-hair px-4 py-3.5">
                <div>
                  <h2 className="m-0 font-display text-[15px] text-desert-sand">Comparables network</h2>
                  <div className="text-[12px] text-desert-muted">Style similarity between players</div>
                </div>
                <span className="ml-auto inline-flex items-center gap-1.5 rounded-md border border-desert-clay/30 bg-desert-clay/10 px-2 py-1 text-[11px] text-desert-clay">
                  <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} aria-hidden><path d="M12 9v4M12 17h.01" /><path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0Z" /></svg>
                  Illustrative — pending a similarity endpoint
                </span>
              </div>
              <div className="bg-desert-sunk">
                <svg viewBox="0 0 640 230" className="block h-auto w-full" role="img" aria-label="Illustrative comparables network preview">
                  <line x1="320" y1="120" x2="150" y2="70" stroke="#E58A52" strokeWidth="2" strokeDasharray="5 6" />
                  <line x1="320" y1="120" x2="500" y2="60" stroke="#E58A52" strokeWidth="2" strokeDasharray="5 6" />
                  <line x1="320" y1="120" x2="170" y2="180" stroke="#2C2014" strokeWidth="1.3" />
                  <line x1="320" y1="120" x2="510" y2="170" stroke="#2C2014" strokeWidth="1.3" />
                  <circle cx="320" cy="120" r="23" fill="none" stroke="#E58A52" strokeOpacity="0.3" strokeWidth="1.5" />
                  <circle cx="320" cy="120" r="16" fill="#E58A52" stroke="rgba(10,8,5,.9)" strokeWidth="2" />
                  <circle cx="150" cy="70" r="11" fill="#2bbf4a" stroke="rgba(10,8,5,.9)" strokeWidth="2" />
                  <circle cx="500" cy="60" r="11" fill="#338ced" stroke="rgba(10,8,5,.9)" strokeWidth="2" />
                  <circle cx="170" cy="180" r="11" fill="#338ced" stroke="rgba(10,8,5,.9)" strokeWidth="2" />
                  <circle cx="510" cy="170" r="10" fill="#0F1613" stroke="#776552" strokeWidth="1.3" />
                  <text x="320" y="92" textAnchor="middle" fill="#F0E9DD" fontSize="11" fontWeight="600">Target</text>
                  <text x="150" y="52" textAnchor="middle" fill="#AD9C81" fontSize="10">In squad</text>
                  <text x="500" y="42" textAnchor="middle" fill="#AD9C81" fontSize="10">Comparable</text>
                </svg>
              </div>
              <div className="flex flex-wrap gap-4 border-t border-desert-hair px-4 py-3 text-[12px] text-desert-muted">
                <span className="inline-flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-full bg-[#2bbf4a]" /> In squad</span>
                <span className="inline-flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-full bg-desert-clay" /> Target</span>
                <span className="inline-flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-full bg-[#338ced]" /> Comparable</span>
                <span className="text-desert-clay">— fit trail</span>
              </div>

              {/* Timeline scrubber (illustrative) */}
              <div className="border-t border-desert-hair px-4 pb-4 pt-3">
                <div className="mb-2 flex items-center gap-2 text-[12px] text-desert-muted">
                  Matches analyzed · drag to move over time
                  <span className="ml-auto tabular text-desert-sand">{scrubLabel}</span>
                </div>
                <div ref={tlRef}
                  className="relative h-[54px] cursor-ew-resize touch-none select-none"
                  onPointerDown={(e) => { dragging.current = true; setFromX(e.clientX) }}
                  onPointerMove={(e) => { if (dragging.current) setFromX(e.clientX) }}
                  onPointerUp={() => { dragging.current = false }}
                  onPointerLeave={() => { dragging.current = false }}>
                  <svg viewBox="0 0 640 54" preserveAspectRatio="none" className="block h-full w-full">
                    {TL_BARS.map((h, i) => {
                      const past = i / TL_BARS.length <= scrub
                      return <rect key={i} x={i * (640 / TL_BARS.length) + 1} y={54 - h}
                        width={640 / TL_BARS.length - 2} height={h} rx="1.5"
                        fill={past ? '#00a888' : '#2C2014'} fillOpacity={past ? 0.55 : 1} />
                    })}
                  </svg>
                  <div className="pointer-events-none absolute -top-1 bottom-4 w-0.5 bg-desert-clay"
                    style={{ left: `${scrub * 100}%`, boxShadow: '0 0 10px rgba(229,138,82,.6)' }}>
                    <span className="absolute -left-[5px] -top-[5px] h-3 w-3 rounded-full bg-desert-clay" />
                  </div>
                </div>
                <div className="mt-1 flex justify-between text-[10.5px] text-desert-faint">
                  <span>1 Oct</span><span>8 Oct</span><span>15 Oct</span><span>22 Oct</span><span>29 Oct</span>
                </div>
              </div>
            </div>

            {/* Real lists */}
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              <div>
                <h2 className="m-0 border-b border-desert-hair pb-3 font-display text-2xl text-desert-sand">
                  Highest valued players
                </h2>
                <div className="mt-2">
                  {stats.topValued.map((p: any, i: number) => (
                    <div key={p.id}
                      className="flex items-center justify-between gap-4 border-b border-desert-hair py-4 last:border-0">
                      <div className="flex min-w-0 items-baseline gap-4">
                        <span className="shrink-0 font-label text-label font-semibold tabular text-desert-faint">
                          {String(i + 1).padStart(2, '0')}
                        </span>
                        <div className="min-w-0">
                          <p className="m-0 truncate font-medium">{p.name}</p>
                          <p className="mt-1 font-label text-label text-desert-muted">{p.position} • {p.currentTeam}</p>
                        </div>
                      </div>
                      <span className={`shrink-0 text-lg tabular ${valueMark(p)}`} title={valueTitle(p)}>
                        {money(p.marketValue)}
                      </span>
                    </div>
                  ))}
                  {stats.topValued.length === 0 && (
                    <p className="py-4 text-sm text-desert-faint">Loading players…</p>
                  )}
                </div>
                {setActiveView && (
                  <button type="button" onClick={() => setActiveView('market')}
                    className="mt-5 font-label text-label text-desert-clay hover:text-desert-sand">
                    See the market tab →
                  </button>
                )}
              </div>

              <div>
                <h2 className="m-0 border-b border-desert-hair pb-3 font-display text-2xl text-desert-sand">
                  Top performers
                </h2>
                <div className="mt-2">
                  {stats.topPerformers.map((p: any, i: number) => (
                    <div key={p.id}
                      className="flex items-center justify-between gap-4 border-b border-desert-hair py-3.5 last:border-0">
                      <div className="flex min-w-0 items-baseline gap-4">
                        <span className="shrink-0 font-label text-label font-semibold tabular text-desert-faint">
                          {String(i + 1).padStart(2, '0')}
                        </span>
                        <div className="min-w-0">
                          <p className="m-0 truncate text-sm font-medium">{p.name}</p>
                          <p className="mt-1 font-label text-label text-desert-muted">{p.position}</p>
                        </div>
                      </div>
                      <span className="shrink-0 font-display text-xl font-bold tabular">
                        {p.performanceIndex.value.toFixed(1)}
                      </span>
                    </div>
                  ))}
                  {stats.topPerformers.length === 0 && (
                    <p className="py-4 text-sm text-desert-faint">Loading…</p>
                  )}
                </div>
                <p className="mt-4 max-w-read text-sm text-desert-muted">
                  Ranked by index across every position. A striker and a centre back
                  are not doing the same job, so compare within a position in
                  Analytics before reading much into the order.
                </p>
              </div>
            </div>
          </div>

          {/* ===================== RIGHT PANEL (illustrative) ===================== */}
          <aside className="flex flex-col gap-4 rounded-[10px] border border-desert-hair bg-desert-surface p-4 xl:sticky xl:top-6 xl:h-fit xl:self-start">
            <span className="inline-flex items-center gap-1.5 self-start rounded-md border border-desert-clay/30 bg-desert-clay/10 px-2 py-1 text-[11px] text-desert-clay">
              <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} aria-hidden><path d="M12 9v4M12 17h.01" /><path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0Z" /></svg>
              Illustrative — example target
            </span>

            <div className="flex flex-wrap items-center gap-2">
              <h3 className="m-0 font-display text-base font-semibold">— Target</h3>
              <span className="ml-auto inline-flex items-center gap-1.5 rounded-md border border-desert-clay/30 bg-desert-clay/10 px-2 py-0.5 text-[11px] text-desert-clay">High match</span>
            </div>
            <div className="text-[12px] text-desert-muted">Left winger · Age — · League: Primera B (CL)</div>

            <div className="flex gap-1 border-b border-desert-hair text-[12.5px] text-desert-muted">
              <span className="-mb-px border-b-2 border-desert-clay pb-1.5 pr-3 text-desert-sand">Overview</span>
              <span className="pb-1.5 pr-3">Metrics</span>
              <span className="pb-1.5 pr-3">Fit</span>
            </div>

            <div className="flex items-center gap-4">
              <svg viewBox="0 0 100 100" className="h-[88px] w-[88px] shrink-0">
                <circle cx="50" cy="50" r="40" fill="none" stroke="var(--sunk,#0A0F0D)" strokeWidth="9" />
                <circle cx="50" cy="50" r="40" fill="none" stroke="#2bbf4a" strokeWidth="9" strokeLinecap="round"
                  strokeDasharray={GAUGE} strokeDashoffset={GAUGE - (gaugeVal / 100) * GAUGE} transform="rotate(-90 50 50)" />
                <text x="50" y="52" textAnchor="middle" className="tabular" fill="#F0E9DD" fontSize="26" fontWeight="700">{gaugeVal}</text>
                <text x="50" y="66" textAnchor="middle" fill="#AD9C81" fontSize="9" letterSpacing="0.12em">MATCH</text>
              </svg>
              <div className="flex min-w-0 flex-1 flex-col gap-2">
                {factors.map((f) => (
                  <div key={f.label} className="text-[12px]">
                    <div className="flex items-baseline justify-between">
                      <span>{f.label}</span><span className="tabular text-desert-muted">{f.v}</span>
                    </div>
                    <div className="mt-0.5 h-1.5 overflow-hidden rounded bg-desert-sunk">
                      <span className="block h-full rounded" style={{ width: `${f.w}%`, background: f.color }} />
                    </div>
                  </div>
                ))}
                <div className="text-[12px]">
                  <div className="flex items-baseline justify-between">
                    <span>Financial</span><span className="text-desert-faint">— no data</span>
                  </div>
                  <div className="mt-0.5 h-1.5 rounded bg-desert-sunk" />
                </div>
              </div>
            </div>
            <div className="flex items-center gap-1.5 text-[11.5px] text-desert-muted">
              Fit coverage: <b className="text-desert-sand">86%</b> — financial couldn&apos;t be read
            </div>

            <div>
              <h4 className="m-0 mb-2 font-display text-[13px] font-semibold">Fit trail · 4 of 4 terms</h4>
              <div className="flex flex-col">
                {trail.map((h, i) => (
                  <div key={i} className="relative flex gap-3 pb-3.5 last:pb-0">
                    {i < trail.length - 1 && <span className="absolute left-[10px] top-[22px] bottom-0 w-px bg-desert-hair" />}
                    <span className="z-10 grid h-[22px] w-[22px] shrink-0 place-items-center rounded-full bg-desert-clay text-[11px] text-[#1a0f06]">{i + 1}</span>
                    <div><div className="text-[12.5px]">{h.t}</div><div className="text-[11px] text-desert-muted">{h.s}</div></div>
                  </div>
                ))}
              </div>
            </div>

            <div className="flex gap-2">
              <button type="button" className="flex-1 rounded-lg border border-desert-hair py-2 text-[12.5px] text-desert-sand">Freeze</button>
              <button type="button" className="flex-1 rounded-lg bg-desert-clay py-2 text-[12.5px] font-semibold text-[#1a0f06]">Replay trail</button>
            </div>

            <div>
              <h4 className="m-0 mb-2 font-display text-[13px] font-semibold">Recent form</h4>
              <svg viewBox="0 0 260 46" className="h-[46px] w-full">
                <path d="M3 28 L39 24 L75 34 L111 16 L147 10 L183 22 L219 8 L257 13" fill="none" stroke="#00a888" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
                <circle cx="257" cy="13" r="4" fill="#00a888" />
              </svg>
            </div>

            <div className="flex flex-col gap-2 text-[12.5px]">
              <div className="flex justify-between"><span className="text-desert-muted">Minutes (90s)</span><span className="tabular">24.3</span></div>
              <div className="flex justify-between"><span className="text-desert-muted">xG + xA / 90</span><span className="tabular">0.61</span></div>
              <div className="flex justify-between"><span className="text-desert-muted">Valuation</span><span className="text-desert-faint">— no data</span></div>
            </div>
          </aside>

        </div>

        <PressFilter />
      </div>
    </div>
  )
}

export default Dashboard
