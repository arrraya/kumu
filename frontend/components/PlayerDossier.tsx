'use client'
import React, { useMemo } from 'react'
import { ArrowRight, GitCompare } from 'lucide-react'
import { METRICS, getMetric, percentileAmong, type Comparable } from '@/lib/metrics'
import { formatMoney } from '@/lib/money'
import { valueMark, valueTitle } from '@/lib/provenance'

/**
 * The player chosen on the pitch: what he produces, against his position, and
 * who produces the same. Everything here is read from the players call the
 * dashboard already makes.
 */
type Props = {
  player: any
  players: any[]
  comparables: Comparable[]
  onSelect: (p: any) => void
  onFindClubs: (p: any) => void
  onCompare: (a: any, b: any) => void
}

const PlayerDossier: React.FC<Props> = ({ player, players, comparables, onSelect, onFindClubs, onCompare }) => {
  const rows = useMemo(
    () => METRICS.map((m) => {
      const v = getMetric(player, m.path)
      return { label: m.label, text: v === null ? '—' : m.fmt(v), pct: percentileAmong(players, player, m.path) }
    }), [player, players])
  const measured = rows.some((r) => r.text !== '—')
  const index = player.performanceIndex?.value
  const thin = player.spatial_profile?.reliable === false

  return (
    <aside className="flex flex-col gap-6 rounded-xl bg-desert-surface p-5" aria-label={`${player.name}, selected player`}>
      <div>
        <h2 className="m-0 text-2xl leading-tight" aria-live="polite">{player.name}</h2>
        <p className="mt-1 text-desert-muted">{player.position}, {player.currentTeam}</p>
        <div className="mt-4 flex gap-8">
          <div>
            <div className="figure">{typeof index === 'number' ? index.toFixed(1) : '—'}</div>
            <div className="label mt-1">Performance index</div>
          </div>
          <div>
            <div className="figure"><span className={valueMark(player)} title={valueTitle(player)}>{formatMoney(player.marketValue)}</span></div>
            <div className="label mt-1">Estimated value</div>
          </div>
        </div>
        {typeof index !== 'number' && (
          <p className="mt-3 text-sm text-flag">Too few matches for an index, so the value is a floor estimate.</p>
        )}
        {thin && <p className="mt-3 text-sm text-flag">Few completed passes. Read the shaded zones loosely.</p>}
      </div>

      <div>
        <h3 className="m-0 text-base">Against other {player.position}s</h3>
        {measured ? (
          <div className="mt-3 grid grid-cols-[auto_minmax(0,1fr)_auto_auto] items-center gap-x-3 gap-y-2 text-sm">
            {rows.map((r) => (
              <React.Fragment key={r.label}>
                <span className="font-label text-desert-muted">{r.label}</span>
                <span className="bar-track">
                  {r.pct !== null && <span className="bar-a block transition-[width] duration-500" style={{ width: `max(3px, ${r.pct}%)` }} />}
                </span>
                <span className="tabular w-6 text-right font-semibold" title="Percentile within the position">{r.pct ?? '—'}</span>
                <span className="tabular w-12 text-right text-desert-faint">{r.text}</span>
              </React.Fragment>
            ))}
          </div>
        ) : <p className="mt-2 text-sm text-desert-muted">The source carries none of these metrics for this player.</p>}
        <p className="mt-3 text-[13px] text-desert-faint">
          Percentile, then the figure per 90 minutes. A dash means there was nothing to rank.
        </p>
      </div>

      {comparables.length > 0 && (
        <div>
          <h3 className="m-0 text-base">Closest output</h3>
          <ul className="-mx-2 mt-2">
            {comparables.map((c) => (
              <li key={c.player.id}>
                <button type="button" onClick={() => onSelect(c.player)}
                  className="flex w-full items-center gap-2.5 rounded-md px-2 py-1.5 text-left hover:bg-desert-panel">
                  <span className="h-2.5 w-2.5 shrink-0 rounded-full bg-oasis" aria-hidden />
                  <span className="min-w-0 flex-1 truncate">{c.player.name}</span>
                  <span className="font-label text-sm text-desert-muted">{c.player.position}, {c.player.currentTeam}</span>
                  <span className="tabular w-9 text-right text-sm font-semibold">{c.gap.toFixed(2)}</span>
                </button>
              </li>
            ))}
          </ul>
          <p className="mt-2 text-[13px] text-desert-faint">
            Average gap across the eight metrics, in standard deviations. Zero would be identical.
          </p>
        </div>
      )}

      <div className="mt-auto flex flex-col gap-2">
        <button type="button" className="btn-primary" onClick={() => onFindClubs(player)}>
          Find clubs that fit <ArrowRight className="h-4 w-4" aria-hidden />
        </button>
        {comparables[0] && (
          <button type="button" className="btn-quiet" onClick={() => onCompare(player, comparables[0].player)}>
            <GitCompare className="h-4 w-4" aria-hidden /> Compare with {comparables[0].player.name.split(' ').slice(-1)[0]}
          </button>
        )}
      </div>
    </aside>
  )
}

export default PlayerDossier
