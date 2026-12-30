'use client'

import React, { useEffect, useMemo, useRef, useState } from 'react';
import { api } from '@/lib/api';
import { saveReport } from '@/lib/reportCache';
import { formatMoney } from '@/lib/money';
import { Player, Team, Match } from '@/types';
import PlayerCard from './PlayerCard';
import ClubSearch from './ClubSearch';
import MatchCard from './MatchCard';
import PerformanceChart from './PerformanceChart';

interface PlayerMatchingProps {
  selectedPlayer: Player | null;
  setSelectedPlayer: (player: Player | null) => void;
  selectedMatch: Match | null;
  setSelectedMatch: (match: Match | null) => void;
  setActiveView: (view: string) => void;
}

const PlayerMatching: React.FC<PlayerMatchingProps> = ({
  selectedPlayer,
  setSelectedPlayer,
  selectedMatch,
  setSelectedMatch,
  setActiveView
}) => {
  // Which direction the question runs. Kumü has always asked "which clubs
  // suit this player"; a scout asks the inverse, and both belong here.
  const [mode, setMode] = useState<'player' | 'club'>('player');
  const [players, setPlayers] = useState<Player[]>([]);
  const [matches, setMatches] = useState<Match[]>([]);
  const [loading, setLoading] = useState(true);
  const [matchesLoading, setMatchesLoading] = useState(false);
  const [filters, setFilters] = useState({
    position: '',
    minAge: '',
    maxAge: '',
    search: ''
  });

  useEffect(() => {
    fetchPlayers();
  }, [filters]);

  // Add this useEffect to fetch matches when a player is selected
  useEffect(() => {
    if (selectedPlayer && selectedPlayer.id) {
      fetchMatches(selectedPlayer.id.toString());
    } else {
      setMatches([]);
    }
  }, [selectedPlayer]);

  const fetchPlayers = async () => {
    try {
      setLoading(true);
      const data = await api.players.getAll({
        limit: 500,
        position: filters.position || undefined,
        min_age: filters.minAge || undefined,
        max_age: filters.maxAge || undefined,
        search: filters.search || undefined
      });
      setPlayers(data);
    } catch (error) {
      console.error('Error fetching players:', error);
    } finally {
      setLoading(false);
    }
  };

  const fetchMatches = async (playerId: string) => {
    try {
      setMatchesLoading(true);
      setSelectedMatch(null);
      
      // For now, pass empty team_ids array - backend will handle it
      const matchData = await api.matches.calculate(playerId, []);
      setMatches(matchData);
    } catch (error) {
      console.error('Error fetching matches:', error);
      setMatches([]);
    } finally {
      setMatchesLoading(false);
    }
  };

  const handlePlayerSelect = (player: Player) => {
    setSelectedPlayer(player);
    setSelectedMatch(null);
    // Matches will be fetched by the useEffect
  };

  const handleViewReport = async (matchOverride?: typeof selectedMatch) => {
    const match = matchOverride ?? selectedMatch;
    if (!selectedPlayer || !match) return;
    try {
      const report = await api.reports.generate(String(selectedPlayer.id), String(match.team.id));
      saveReport(selectedPlayer.id, report);
      setSelectedMatch(match);
      setActiveView("report");
    } catch (error) {
      console.error("Error generating report:", error);
    }
  };

  const hasAges = players.some((p) => typeof p.age === 'number') || !!(filters.minAge || filters.maxAge);
  const ordered = useMemo(
    () => [...players].sort((a, b) => (b.performanceIndex?.value ?? -1) - (a.performanceIndex?.value ?? -1)),
    [players]);

  // A player chosen on another screen may sit far down the list; bring his row
  // into view inside the list, without moving the page.
  const list = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const row = list.current?.querySelector<HTMLElement>('[aria-pressed="true"]');
    if (row && list.current) list.current.scrollTop = row.offsetTop - list.current.offsetTop - 80;
  }, [selectedPlayer?.id, ordered]);

  return (
    <div className="page">
      <div className="mb-7">
        <h1 className="page-title">
          {mode === 'player' ? 'Player matching' : 'Club search'}
        </h1>
        <p className="page-lede">
          {mode === 'player'
            ? 'Pick a player. Kümü ranks the clubs he could join by how well style, level and budget line up.'
            : 'Say what the club needs. Kümü ranks the players who could fill it, and says how much of the brief it could judge for each one.'}
        </p>
      </div>

      <div className="seg mb-8" role="group" aria-label="Where to start">
        {([['player', 'From a player'], ['club', 'From a club']] as const).map(([m, label]) => (
          <button key={m} type="button" onClick={() => setMode(m)} aria-pressed={mode === m} className="seg-item">{label}</button>
        ))}
      </div>

      {mode === 'club' && <ClubSearch />}
      {mode === 'player' && (
      <>
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[340px_minmax(0,1fr)] lg:gap-8">
        <section aria-label="Players" className="flex min-w-0 flex-col rounded-xl bg-desert-surface p-3 lg:sticky lg:top-[84px] lg:h-[calc(100vh-108px)]">
          <div className="grid grid-cols-2 gap-2 px-1 pb-3 pt-1">
            <input type="text" placeholder="Search a player" aria-label="Search a player" className="field col-span-2"
              value={filters.search} onChange={(e) => setFilters({ ...filters, search: e.target.value })} />
            <select aria-label="Position" className="field col-span-2" value={filters.position}
              onChange={(e) => setFilters({ ...filters, position: e.target.value })}>
              <option value="">All positions</option>
              {['GK', 'CB', 'RB', 'LB', 'CDM', 'CM', 'CAM', 'RW', 'LW', 'ST'].map((p) => <option key={p} value={p}>{p}</option>)}
            </select>
            {/* The age filter appears when the data has ages to filter by. */}
            {hasAges && (['minAge', 'maxAge'] as const).map((k) => (
              <input key={k} type="number" className="field" value={filters[k]}
                placeholder={k === 'minAge' ? 'Min age' : 'Max age'} aria-label={k === 'minAge' ? 'Minimum age' : 'Maximum age'}
                onChange={(e) => setFilters({ ...filters, [k]: e.target.value })} />
            ))}
          </div>
          <p className="m-0 px-2 pb-2 text-[13px] text-desert-faint" aria-live="polite">
            {loading ? 'Loading players…' : `${players.length} player${players.length === 1 ? '' : 's'}, best index first`}
          </p>
          <div ref={list} className="min-h-0 flex-1 overflow-y-auto max-lg:max-h-[300px]">
            {ordered.map((player) => (
              <PlayerCard key={player.id} player={player} onClick={() => handlePlayerSelect(player)}
                isSelected={selectedPlayer?.id === player.id} />
            ))}
            {!loading && players.length === 0 && (
              <p className="px-2 py-4 text-sm text-desert-muted">Nobody matches. Clear the search or choose another position.</p>
            )}
          </div>
        </section>

        <div className="min-w-0">
          {selectedPlayer ? (
            <>
              <div className="panel mb-8">
                <div>
                  <div>
                    <h2 className="m-0 text-3xl">{selectedPlayer.name}</h2>
                    {/* "age n/a" was printed unconditionally, from the days when
                        no source carried a birth date. Some do now, so this card
                        said "age n/a" about a player whose scouting report, one
                        click away, opened with "Age 22". Same player, two screens,
                        two answers. */}
                    <div className="text-desert-muted mt-1">
                      {selectedPlayer.position}, {selectedPlayer.nationality}
                      {typeof selectedPlayer.age === 'number' ? (
                        <span>{', '}age {selectedPlayer.age}</span>
                      ) : (
                        <span className="text-desert-faint" title="This data source carries no birth date for this player">
                          {', '}age not recorded
                        </span>
                      )}
                    </div>
                    {/* And the fee: `?? 0` in the normaliser turned an absent
                        valuation into €0.0M, labelled "(estimated)" - a figure
                        Kumü never estimated, presented as one it had. The
                        estimate does exist, but it is made per club and shown
                        on the match cards below as the recommended offer. */}
                    <div className="text-desert-muted">
                      {typeof selectedPlayer.marketValue === 'number'
                        && selectedPlayer.marketValue > 0 ? (
                        <>
                          <span className="is-estimated" title="Estimated by Kümü from the performance index">{formatMoney(selectedPlayer.marketValue)}</span>
                        </>
                      ) : (
                        <span className="text-desert-faint text-sm">
                          No valuation supplied. Each club below carries a recommended offer.
                        </span>
                      )}
                    </div>
                  </div>
                </div>
                
                {selectedPlayer.performanceIndex && (
                  <PerformanceChart player={selectedPlayer} />
                )}
              </div>

              <div>
                <h2 className="m-0 mb-4 text-2xl">Clubs that fit</h2>
                {matchesLoading ? (
                  <p className="text-desert-muted">Scoring every club…</p>
                ) : matches.length > 0 ? (
                  <div className="grid grid-cols-1 gap-4 2xl:grid-cols-3 md:grid-cols-2">
                    {matches.map((match, index) => (
                      <MatchCard
                        key={index}
                        match={match}
                        onClick={() => setSelectedMatch(match)}
                        isSelected={selectedMatch === match}
                        onViewReport={handleViewReport}
                      />
                    ))}
                  </div>
                ) : (
                  <p className="max-w-read text-desert-muted">No club reaches a fit of 60 for this player. Try another player, or start from a club.</p>
                )}
              </div>

            </>
          ) : (
            <div className="absent">
              <h2 className="m-0 text-xl">Choose a player from the list</h2>
              <p className="mt-2 max-w-read text-desert-muted">His clubs appear here, best fit first, each with a recommended offer and a report you can open.</p>
            </div>
          )}
        </div>
      </div>
      </>
      )}
    </div>
  );
};

export default PlayerMatching;
