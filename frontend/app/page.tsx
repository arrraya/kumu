'use client'

import { useEffect, useState } from 'react'
import dynamic from 'next/dynamic'
import type { Player, Match } from '@/types'
import { api } from '@/lib/api'
import Shell from '@/components/Shell'

const Dashboard = dynamic(() => import('@/components/Dashboard'), { ssr: false })
const PlayerMatching = dynamic(() => import('@/components/PlayerMatching'), { ssr: false })
const ScoutingReport = dynamic(() => import('@/components/ScoutingReport'), { ssr: false })
const Analytics = dynamic(() => import('@/components/Analytics'), { ssr: false })
const Market = dynamic(() => import('@/components/Market'), { ssr: false })
const Squads = dynamic(() => import('@/components/Squads'), { ssr: false })
const DataUpload = dynamic(() => import('@/components/DataUpload'), { ssr: false })

export default function Home() {
  const [activeView, setActiveView] = useState('dashboard')
  const [selectedPlayer, setSelectedPlayer] = useState<Player | null>(null)
  const [selectedMatch, setSelectedMatch] = useState<Match | null>(null)
  const [pair, setPair] = useState<[Player, Player] | null>(null)

  // Every view opens at its top. Without this a report opened from a card low
  // on the page arrived already scrolled past its own title.
  useEffect(() => { window.scrollTo(0, 0) }, [activeView])

  const findClubs = (p: Player) => {
    setSelectedPlayer(p); setSelectedMatch(null); setActiveView('matching')
  }

  return (
    <Shell
      activeView={activeView}
      setActiveView={setActiveView}
      // On the dashboard the player is found on the pitch, where the reader
      // already is. From anywhere else the search leads to his club matches.
      onSearchPick={(p: Player) => (activeView === 'dashboard' && api.players.inReference(p.id) ? setSelectedPlayer(p) : findClubs(p))}
    >
      {activeView === 'dashboard' && (
        <Dashboard
          selectedPlayer={selectedPlayer}
          onSelectPlayer={setSelectedPlayer}
          onFindClubs={findClubs}
          onCompare={(a: Player, b: Player) => { setPair([a, b]); setActiveView('analytics') }}
        />
      )}

      {activeView === 'matching' && (
        <PlayerMatching
          selectedPlayer={selectedPlayer}
          setSelectedPlayer={(player: Player | null) => setSelectedPlayer(player)}
          selectedMatch={selectedMatch}
          setSelectedMatch={(match: Match | null) => setSelectedMatch(match)}
          setActiveView={setActiveView}
        />
      )}

      {activeView === 'report' && (
        <ScoutingReport player={selectedPlayer} match={selectedMatch} onStart={() => setActiveView('matching')} />
      )}

      {activeView === 'analytics' && <Analytics initial={pair} />}
      {activeView === 'market' && <Market />}
      {activeView === 'squads' && <Squads />}
      {activeView === 'upload' && <DataUpload />}
    </Shell>
  )
}
