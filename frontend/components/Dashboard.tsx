'use client'

import React, { useState, useEffect } from 'react'
import { api } from '@/lib/api'
import { valueMark, valueTitle, money } from '@/lib/provenance'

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

  return (
    <div className="min-h-screen bg-desert-bg text-desert-sand">
      <div className="mx-auto flex max-w-7xl flex-col gap-7 px-4 py-9 sm:px-6 lg:px-8">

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
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
          {statCards.map((stat, index) => (
            <div key={index}
              className="flex flex-col gap-2 rounded-[10px] border border-desert-hair bg-desert-surface p-3.5">
              <div className="font-label text-[11px] uppercase tracking-[0.1em] text-desert-muted">
                {stat.title}
              </div>
              <div className={`font-display text-[28px] leading-none tabular ${stat.estimated ? 'is-estimated' : ''}`}
                title={stat.estimated ? 'Estimated from league anchors — no observed fee' : undefined}>
                {stat.value}
              </div>
              {stat.note && <div className="tabular text-[11.5px] text-desert-muted">{stat.note}</div>}
            </div>
          ))}
        </div>

        {/* Comparables network — illustrative preview (no similarity endpoint yet) */}
        <div className="overflow-hidden rounded-[10px] border border-desert-hair bg-desert-surface">
          <div className="flex flex-wrap items-center gap-3 border-b border-desert-hair px-4 py-3.5">
            <div>
              <h2 className="m-0 font-display text-[15px] text-desert-sand">Comparables network</h2>
              <div className="text-[12px] text-desert-muted">Style similarity between players</div>
            </div>
            <span className="ml-auto inline-flex items-center gap-1.5 rounded-md border border-desert-clay/30 bg-desert-clay/10 px-2 py-1 text-[11px] text-desert-clay">
              <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden><path d="M12 9v4M12 17h.01" /><path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0Z" /></svg>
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
    </div>
  )
}

export default Dashboard
