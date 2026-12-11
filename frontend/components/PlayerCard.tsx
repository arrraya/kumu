'use client'

import React from 'react'
import { User, Activity, DollarSign, Flag } from 'lucide-react'
import { Player } from '@/types'
import { formatMoney } from '@/lib/money'

interface PlayerCardProps {
  player: Player
  onClick: () => void
  isSelected?: boolean
}

const PlayerCard: React.FC<PlayerCardProps> = ({ player, onClick, isSelected }) => {
  // Safely access nested properties with fallbacks
  const performanceValue = player?.performanceIndex?.value || 0
  const trend = player?.performanceIndex?.trend || 0
  // Not `|| 0`: formatMoney prints a dash for an absent value and €0K for
  // a zero, and a player with no valuation is the first of those.
  const marketValue = player?.marketValue ?? null
  
  return (
    <div 
      className={`bg-desert-surface rounded-lg shadow-md p-6 cursor-pointer transition-all hover:shadow-lg ${
        isSelected ? 'ring-2 ring-ink' : ''
      }`}
      onClick={onClick}
    >
      <div className="flex items-center justify-between mb-4">
        <div className="flex items-center gap-3">
          <div className="w-12 h-12 bg-desert-sunk rounded-full flex items-center justify-center">
            <User className="w-6 h-6 text-desert-muted" />
          </div>
          <div>
            <h3 className="font-semibold text-lg">{player.name}</h3>
            <p className="text-sm text-desert-muted">{player.position}</p>
          </div>
        </div>
      </div>
      
      <div className="space-y-2">
        <div className="flex items-center gap-2">
          <Activity className="w-3 h-3 text-desert-faint" />
          <span className="text-desert-muted">
            {performanceValue > 0 ? `Index: ${performanceValue.toFixed(1)}` : 'Index: not enough matches'}
          </span>
        </div>
        <div className={`flex items-center gap-1 ${
          trend > 0 ? 'text-desert-sand' : trend < 0 ? 'text-[#e5655a]' : 'text-desert-muted'
        }`}>
          <span className="text-sm">
            Trend: {trend > 0 ? '+' : ''}{trend.toFixed(1)}
          </span>
        </div>
        <div className="flex items-center gap-2">
          <Flag className="w-3 h-3 text-desert-faint" />
          <span className="text-sm text-desert-muted">{player.nationality}</span>
        </div>
        <div className="flex items-center gap-2">
          <DollarSign className="w-3 h-3 text-desert-faint" />
          <span className="text-sm text-desert-muted">
            {formatMoney(marketValue)}
          </span>
        </div>
      </div>
    </div>
  )
}

export default PlayerCard
