'use client'

import React, { useState, useEffect } from 'react';
import { 
  LineChart, Line, BarChart, Bar, RadarChart, PolarGrid, 
  PolarAngleAxis, PolarRadiusAxis, Radar, XAxis, YAxis, 
  CartesianGrid, Tooltip, Legend, ResponsiveContainer, Cell 
} from 'recharts';
import { 
  User, TrendingUp, DollarSign, Target, FileText, 
  ChevronRight, Activity, Shield, Zap, Users, Eye 
} from 'lucide-react';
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

  const formatCurrency = formatMoney;

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-10">
      <div className="masthead mb-8">
        <div className="label text-desert-clay mb-3">
          Matching · {mode === 'player' ? 'which clubs fit a player' : 'which players fit a club'}
        </div>
        <h1 className="font-display text-4xl md:text-5xl leading-none m-0">
          {mode === 'player' ? 'Player matching' : 'Club search'}
        </h1>
        <p className="mt-4 max-w-read text-lg text-desert-muted">
          {mode === 'player'
            ? 'Pick a player and Kumü ranks the clubs they could join by how well the squad, the style and the budget actually line up.'
            : 'Start from the squad. Say what the club needs and Kumü ranks the players who could fill it — saying, for each one, how much of the brief it could actually judge.'}
        </p>
      </div>

      <div className="flex gap-0 mb-10 border-b border-desert-faint">
        {([['player', 'From a player'], ['club', 'From a club']] as const).map(([m, label]) => (
          <button
            key={m}
            type="button"
            onClick={() => setMode(m)}
            className={`font-label text-label font-semibold uppercase px-4 py-3 border-b-2 -mb-px ${
              mode === m
                ? 'border-clay text-desert-sand'
                : 'border-transparent text-desert-faint hover:text-desert-muted'
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {mode === 'club' && <ClubSearch />}
      {mode === 'player' && (
      <>
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
        <div className="lg:col-span-1">
          <div className="bg-desert-surface border border-desert-hair p-5 mb-5">
            <h3 className="text-lg font-semibold mb-4">Filters</h3>
            <div className="space-y-4">
              <input
                type="text"
                placeholder="Search players..."
                className="w-full p-2 border rounded-lg"
                value={filters.search}
                onChange={(e) => setFilters({...filters, search: e.target.value})}
              />
              <select
                className="w-full p-2 border rounded-lg"
                value={filters.position}
                onChange={(e) => setFilters({...filters, position: e.target.value})}
              >
                <option value="">All Positions</option>
                <option value="GK">GK</option>
                <option value="CB">CB</option>
                <option value="RB">RB</option>
                <option value="LB">LB</option>
                <option value="CDM">CDM</option>
                <option value="CM">CM</option>
                <option value="CAM">CAM</option>
                <option value="RW">RW</option>
                <option value="LW">LW</option>
                <option value="ST">ST</option>
              </select>
              <div className="grid grid-cols-2 gap-2">
                <input
                  type="number"
                  placeholder="Min Age"
                  className="p-2 border rounded-lg"
                  value={filters.minAge}
                  onChange={(e) => setFilters({...filters, minAge: e.target.value})}
                />
                <input
                  type="number"
                  placeholder="Max Age"
                  className="p-2 border rounded-lg"
                  value={filters.maxAge}
                  onChange={(e) => setFilters({...filters, maxAge: e.target.value})}
                />
              </div>
            </div>
          </div>
          
          <div className="bg-desert-surface rounded-lg shadow-md p-4">
            <h3 className="text-lg font-semibold mb-4">Available Players</h3>
            {loading ? (
              <div>Loading players...</div>
            ) : (
              <div className="space-y-4">
                {players.map((player) => (
                  <PlayerCard
                    key={player.id}
                    player={player}
                    onClick={() => handlePlayerSelect(player)}
                    isSelected={selectedPlayer?.id === player.id}
                  />
                ))}
              </div>
            )}
          </div>
        </div>

        <div className="lg:col-span-2">
          {selectedPlayer ? (
            <>
              <div className="bg-desert-surface p-6 rounded-lg shadow-md mb-6">
                <div className="flex items-center gap-6">
                  <div className="w-24 h-24  bg-desert-sunk flex items-center justify-center">
                    <User className="w-12 h-12 text-desert-muted" />
                  </div>
                  <div className="flex-1">
                    <h2 className="text-2xl font-bold text-desert-sand">{selectedPlayer.name}</h2>
                    {/* "age n/a" was printed unconditionally, from the days when
                        no source carried a birth date. Some do now, so this card
                        said "age n/a" about a player whose scouting report, one
                        click away, opened with "Age 22". Same player, two screens,
                        two answers. */}
                    <div className="text-desert-muted mt-1">
                      {selectedPlayer.position} • {selectedPlayer.nationality}
                      {typeof selectedPlayer.age === 'number' ? (
                        <span>{' '}• age {selectedPlayer.age}</span>
                      ) : (
                        <span className="text-desert-faint" title="This data source carries no birth date for this player">
                          {' '}• age not recorded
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
                          {formatMoney(selectedPlayer.marketValue)}
                          <span className="text-desert-faint text-sm" title="Kumu-estimated value derived from the performance index">
                            {' '}(estimated)
                          </span>
                        </>
                      ) : (
                        <span className="text-desert-faint text-sm">
                          No valuation supplied — see the recommended offer per club below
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
                <h3 className="text-xl font-semibold mb-4">Compatible Teams</h3>
                {matchesLoading ? (
                  <div>Loading matches...</div>
                ) : matches.length > 0 ? (
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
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
                  <div>No compatible teams found</div>
                )}
              </div>

            </>
          ) : (
            <div className="bg-desert-sunk rounded-lg p-12 text-center">
              <User className="w-16 h-16 text-desert-faint mx-auto mb-4" />
              <p className="text-desert-muted">Select a player to see matching teams</p>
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
