'use client'

import React from 'react'
import { Player } from '@/types'
import { formatMoney } from '@/lib/money'
import { valueMark, valueTitle } from '@/lib/provenance'

interface PlayerCardProps {
  player: Player
  onClick: () => void
  isSelected?: boolean
}

/** One player as a row in the matching list: who, what he does, how good. */
const PlayerCard: React.FC<PlayerCardProps> = ({ player, onClick, isSelected }) => {
  const index = player?.performanceIndex?.value
  return (
    <button type="button" onClick={onClick} aria-pressed={!!isSelected}
      className={`flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-left transition-colors ${
        isSelected ? 'bg-desert-clay text-desert-ink' : 'hover:bg-desert-panel'}`}>
      <span className="min-w-0 flex-1">
        <span className="block truncate font-semibold">{player.name}</span>
        <span className={`block truncate text-[13px] ${isSelected ? '' : 'text-desert-muted'}`}>{player.position}, {player.nationality}</span>
      </span>
      <span className="shrink-0 text-right">
        <span className="tabular block font-semibold" title={index ? 'Performance index' : 'Too few matches for an index'}>
          {index ? index.toFixed(1) : '—'}
        </span>
        <span className={`tabular block text-[13px] ${isSelected ? '' : `text-desert-muted ${player.marketValue ? valueMark(player) : ''}`}`} title={valueTitle(player)}>
          {formatMoney(player?.marketValue ?? null)}
        </span>
      </span>
    </button>
  )
}

export default PlayerCard
