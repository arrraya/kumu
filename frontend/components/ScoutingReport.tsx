'use client'

import React, { useState, useEffect } from 'react';
import { 
  FileText, TrendingUp, Shield, DollarSign, Target, AlertTriangle, 
  Users, Activity, Calendar, Briefcase, Check, AlertCircle, Download,
  ChevronRight, BarChart3, Eye
} from 'lucide-react';
import { 
  BarChart, Bar, RadarChart, PolarGrid, PolarAngleAxis, PolarRadiusAxis, 
  Radar, LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, 
  ResponsiveContainer, Cell 
} from 'recharts';
import { Player, Match } from '@/types';
import { api } from '@/lib/api';
import { loadReport, saveReport } from '@/lib/reportCache';
import { formatMoney } from '@/lib/money';
import PitchMap from '@/components/PitchMap'
import PoseClip from '@/components/PoseClip'

const TIP = { background: '#2D2217', border: '1px solid #7A654E', borderRadius: 8, color: '#F6EDDF', fontSize: 13 }

const providerName = (v: string) =>
  /statsbomb|^wc/i.test(v) ? 'StatsBomb' : /skillcorner/i.test(v) ? 'SkillCorner' : v.replace(/[_-]/g, ' ')

const MARKETS: Record<string, string> = { a_league: 'A-League', la_liga: 'La Liga', mls: 'MLS', liga_mx: 'Liga MX', serie_a: 'Serie A', ligue_1: 'Ligue 1' }
const marketName = (v: string) =>
  MARKETS[v] ?? v.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase())

interface ScoutingReportProps {
  onStart: () => void;
  player: Player | null;
  match: Match | null;
}

interface ScoutingReportData {
  report_metadata: {
    generated_date: string;
    player_name: string;
    player_id: string;
    team_name: string;
    team_id: string;
    report_id?: number;
    data_coverage?: {
      available_fields: number;
      total_fields: number;
      coverage_pct: number;
      missing_fields: string[];
    };
  };
  executive_summary: {
    // Nullable because an unscored player has no verdict: the generator
    // dropped the placeholder 75 that used to guarantee one. Declared
    // non-null here, TypeScript would have waved through the very render
    // that crashes on it.
    recommendation: string | null;
    action: string | null;
    match_score: number | null;
    overall_percentile: number | null;
    metric_percentile_average?: number | null;
    percentile_basis?: string | null;
    basis?: string | null;
    // How much of the match score could be read. Absent at full coverage:
    // a caveat that is always there is decoration.
    match_basis?: string | null;
    // Why the verdict is lower than the fit alone would give.
    verdict_basis?: string | null;
    key_findings: any[];
    executive_statement: string;
  };
  statistical_overview: {
    position_specific_analysis: any;
    statistical_strengths: string[];
    statistical_weaknesses: string[];
    consistency_rating: {
      rating: string | null;
      score: number | null;
      basis?: string | null;
    };
    form_trajectory: {
      trend: string | null;
      direction: string | null;
      slope?: number | null;
      basis?: string | null;
    };
    percentile_population?: string | null;
    percentile_basis?: string | null;
    // Declared here since before today. The backend computed both and the
    // response model dropped them, so the two lines the interface was
    // written to show never arrived.
    metrics_basis?: string | null;
  };
  tactical_analysis: {
    formation_compatibility: {
      // No score. It was never one: see _assess_formation_fit.
      fit: string | null;
      formation: string | null;
      note: string;
      club_needs_position: boolean | null;
      basis?: string | null;
    };
    style_compatibility: {
      compatibility_score: number | null;
      demand_share: number | null;
      player_style: string | null;
      player_style_basis?: string | null;
      notes: string[];
      basis?: string | null;
    };
    role_suitability: {
      // Null where the measured criteria cannot separate the roles: the
      // comparison is between intervals, and overlapping ones decide
      // nothing. basis says which roles are still in contention.
      best_role: string | null;
      recommendation: string | null;
      basis?: string | null;
    };
    tactical_flexibility: {
      primary_position: string;
      alternative_positions: string[];
      versatility_score: number;
      tactical_flexibility: string;
    };
  };
  physical_profile: {
    // Partial, and empty when the source carries no tracking data. The type
    // says so, so a missing block is a case the compiler makes you handle
    // rather than a zero that slips through looking like a measurement.
    athletic_scores: Partial<Record<'speed' | 'endurance' | 'intensity',
      { score: number; rating: string }>>;
    athletic_scores_basis?: string | null;
    physical_age_analysis: {
      current_age: number | null;
      development_stage: string | null;
      peak_years_remaining: number | null;
      basis?: string | null;
    };
    injury_risk_factors: {
      risk_level: string | null;
      risk_score: number | null;
      risk_factors: string[];
      mitigation_suggestions: string[];
      basis?: string | null;
    };
  };
  market_analysis: {
    current_market_value: number | null;
    // Null for a player with neither a price nor an index: there is
    // nothing to value and `_no_market_analysis` says so in `basis`. Typed
    // non-null, reading `.assessment` off it took the whole tab down for
    // five of the hundred and one A-League players.
    value_assessment: {
      assessment: string;
      // Null where no return was computed: the verdict needs one, and
      // _value_recommendation says so rather than guessing.
      recommendation: string | null;
      // Null when both sides of the ratio are Kumu's own estimate from the
      // same formula: the comparison measures the formula, not the player.
      value_ratio: number | null;
      vs_comparables: string | null;
      basis?: string | null;
    } | null;
    // Both null together for a player with no age: the projection is a
    // statement about career stage, and the return reads the projection's
    // third year as the resale. Typed non-null, Object.entries(null) took
    // the whole tab down.
    value_projections: {
      [key: string]: { value: number; age: number; change_pct: number };
    } | null;
    roi_analysis: {
      roi_percentage: number;
      breakeven_period: string;
      risk_adjusted_roi: number;
    } | null;
    basis?: string | null;
  };
  comparison_analysis: {
    // Every figure here is null when the player has no performance index:
    // there is nothing to compare, and the backend says so in `basis`.
    squad_comparison: {
      performance_improvement_pct?: number | null;
      performance_improvement: string | null;
      immediate_impact: string | null;
      position_upgrade: boolean | null;
      basis?: string | null;
      current_options?: { name: string; team?: string | null; performance_index: number | null }[];
    };
    league_comparison: {
      positional_percentile?: number | null;
      league_percentile: number | null;
      peer_count?: number | null;
      basis?: string | null;
      vs_top_performers: string | null;
      statistical_rank: string | null;
    };
    upgrade_assessment: string;
  };
  risk_assessment: {
    overall_risk_level: string | null;
    risk_score: number | null;
    risk_basis?: string | null;
    risk_factors: {
      [key: string]: {
        score: number | null;
        level: string | null;
        basis?: string | null;
      };
    };
    mitigation_plan: string[];
  };
  negotiation_strategy: {
    negotiation_position: {
      strength: string | null;
      score: number | null;
      factors: string[];
      basis?: string | null;
    };
    offer_strategy: {
      opening_offer: number;
      target_offer: number | null;
      maximum_offer: number | null;
      walk_away_price: number | null;
      basis?: string | null;
    };
    timeline: {
      initial_contact: string;
      first_offer: string;
      negotiation_window: string;
      urgency?: string | null;
      basis?: string | null;
    };
    tactics: string[];
  };
  // What this source does not carry, for this player and this club. Empty
  // when it carries everything the report asked of it.
  source_notes?: string[];
  // Which yardsticks produced these figures. Absent on reports written
  // before Kumü recorded them, which is the honest answer for those.
  basis?: {
    provider?: string | null;
    index_reference?: {
      peers?: number;
      population?: number;
      as_of?: string | null;
      fingerprint?: string;
    } | null;
    index_scaled?: boolean;
    fee_anchor?: { market?: string; value?: number; source?: string } | null;
    value_anchor?: { market?: string; value?: number; source?: string } | null;
    contract_version?: string;
  };
}

const ScoutingReport: React.FC<ScoutingReportProps> = ({ player, match, onStart }) => {
  const [report, setReport] = useState<ScoutingReportData | null>(null);
  const [activeSection, setActiveSection] = useState('executive');
  const [loading, setLoading] = useState(true);
  // Destination clubs, so a report can be run against any club rather than
  // only the ones that made the player's top-10 match cards.
  const [clubs, setClubs] = useState<any[]>([]);
  const [switchingTeam, setSwitchingTeam] = useState(false);

  const [cachedAt, setCachedAt] = useState<number | null>(null);

  useEffect(() => {
    // Only this player's report, and only if it is recent. See lib/reportCache.
    const cached = loadReport(player?.id);
    if (cached) {
      setReport(cached.report);
      setCachedAt(cached.stale ? cached.savedAt : null);
    } else {
      setReport(null);
      setCachedAt(null);
    }
    setLoading(false);
  }, [player, match]);

  useEffect(() => {
    const loadClubs = async () => {
      try {
        const teams = await api.teams.getAll({ limit: 100 });
        setClubs((teams || []).filter((t: any) => t.teamType !== 'national'));
      } catch (error) {
        console.error('Could not load clubs:', error);
      }
    };
    loadClubs();
  }, []);

  const regenerateForTeam = async (teamId: string) => {
    const playerId = report?.report_metadata?.player_id;
    if (!playerId || !teamId) return;
    try {
      setSwitchingTeam(true);
      const fresh = await api.reports.generate(String(playerId), String(teamId));
      saveReport(playerId, fresh);
      setReport(fresh);
      setCachedAt(null);
    } catch (error) {
      console.error('Could not regenerate report:', error);
      alert('Could not generate the report for that club.');
    } finally {
      setSwitchingTeam(false);
    }
  };

  const [downloadingPdf, setDownloadingPdf] = useState(false);

  const handleDownloadPdf = async () => {
    const reportId = report?.report_metadata?.report_id;
    if (!reportId) {
      alert("PDF not available for this report yet. Please regenerate the report.");
      return;
    }
    try {
      setDownloadingPdf(true);
      await api.reports.downloadPdf(reportId, report?.report_metadata?.player_name);
    } catch (error) {
      console.error("Error downloading PDF:", error);
      alert("Failed to download PDF. Please try again.");
    } finally {
      setDownloadingPdf(false);
    }
  };

  /**
   * There used to be a generateMockReport() here: ~150 lines that invented a
   * complete scouting report — athletic scores, injury risk, negotiation
   * figures — and rendered it exactly like a real one, with no label and no
   * visual difference. It ran whenever no report was in localStorage.
   *
   * A product whose argument is that it marks every figure's provenance
   * cannot have a path that fabricates the whole document. Absence is now
   * shown as absence.
   */

  // Tolerates absence: a client whose feed carries no valuations should see a
  // dash, not "€NaNM". Shared with every other component since a fee under
  // €1M used to print as €0.8M here and €823K two panels away.
  const formatCurrency = formatMoney;
  const formatPercentage = (value: number) => `${value.toFixed(1)}%`;

  const sections = [
    { id: 'executive', name: 'Summary', icon: FileText },
    { id: 'statistical', name: 'Statistics', icon: TrendingUp },
    { id: 'tactical', name: 'Tactical fit', icon: Target },
    { id: 'physical', name: 'Physical profile', icon: Activity },
    { id: 'market', name: 'Market', icon: DollarSign },
    { id: 'comparison', name: 'Comparison', icon: Users },
    { id: 'risk', name: 'Risk', icon: Shield },
    { id: 'negotiation', name: 'Negotiation', icon: Briefcase }
  ];

  /**
   * 1st, 2nd, 3rd, 92nd. The report printed "92th" on a figure set at display
   * size; English ordinals are irregular in the units digit except in the
   * teens, which is the whole rule.
   */
  // A comparison Kumü could not make shows as n/a: never 0, never NaN.
  const isNum = (v: unknown): v is number =>
    typeof v === 'number' && Number.isFinite(v)
  const signedPct = (v: number | null | undefined): string =>
    isNum(v) ? `${v > 0 ? '+' : ''}${v.toFixed(1)}%` : 'n/a'

  const ordinal = (n: number): string => {
    const v = Math.abs(Math.round(n)) % 100
    const suffix = v >= 11 && v <= 13 ? 'th'
      : ['th', 'st', 'nd', 'rd'][Math.abs(Math.round(n)) % 10] ?? 'th'
    return `${Math.round(n)}${suffix}`
  }

  const PercentileBar = ({ percentile, label }: { percentile: number; label: string }) => (
    <div className="mb-4">
      <div className="flex justify-between text-sm mb-1">
        <span className="text-desert-muted">{label}</span>
        <span className="font-medium">{ordinal(percentile)} percentile</span>
      </div>
      <div className="w-full bg-desert-sunk h-2">
        <div
          className="h-2 bg-desert-clay transition-all duration-500"
          style={{ width: `${percentile}%` }}
        />
      </div>
    </div>
  );

  const RiskMeter = ({
    score,
    level,
    basis,
  }: {
    score: number | null;
    level: string | null;
    // Passed in rather than read off `report` from the enclosing scope:
    // TypeScript narrows `report` where it is rendered, not inside a
    // nested component, so the closure saw it as possibly null and the
    // production build refused to compile. A prop is also the honest
    // shape - the meter already takes everything else it draws.
    basis?: string | null;
  }) => {
    // An unassessed overall risk has no needle to point and no percentage to
    // print. It used to arrive as a number because every sub-risk reported one
    // whether or not it had anything to measure.
    if (score === null || level === null) {
      return (
        <div className="absent max-w-read">
          <h3 className="m-0 mb-2 text-base">Overall risk: not assessed</h3>
          <p className="text-sm text-desert-muted">
            {basis ?? 'No risk could be assessed from this source.'}
          </p>
        </div>
      );
    }
    const rotation = (score / 100) * 180 - 90;
    
    return (
      <div className="mx-auto max-w-md">
        <svg viewBox="0 0 100 60" className="mx-auto block w-36">
          <path
            d="M 10 50 A 40 40 0 0 1 90 50"
            fill="none"
            stroke="#3A2D20"
            strokeWidth="8"
          />
          <path
            d="M 10 50 A 40 40 0 0 1 90 50"
            fill="none"
            stroke="url(#riskGradient)"
            strokeWidth="8"
            strokeDasharray={`${score * 1.26} 126`}
          />
          <defs>
            <linearGradient id="riskGradient">
              <stop offset="0%" stopColor="#D9743A" />
              <stop offset="50%" stopColor="#E6B65C" />
              <stop offset="100%" stopColor="#F2806F" />
            </linearGradient>
          </defs>
          <line
            x1="50"
            y1="50"
            x2="50"
            y2="20"
            stroke="#C9B79F"
            strokeWidth="2"
            transform={`rotate(${rotation} 50 50)`}
          />
          <circle cx="50" cy="50" r="3" fill="#C9B79F" />
        </svg>
        <div className="text-center mt-2">
          <div className="text-lg font-semibold">{level} risk</div>
          {/* Not "15.1% risk". These are weighted flags summed onto a 0-100
              scale, and a per-cent sign makes them read as the chance of
              something happening. A probability is what you publish when the
              model has been validated against observed outcomes and you can
              state its hit rate; Kumü has no observed transfers and no injury
              outcomes, so it publishes a score and a band, which is what the
              field does in the same position. The decimal went too: the flags
              come in units of ten and fifteen, so a tenth of a point is
              precision the inputs do not have. */}
          <div className="text-sm text-desert-muted">score {Math.round(score)} of 100</div>
        </div>
        {/* `basis` reached this component and was used only on the branch
            where there is no score - so the one case that needs it most, a
            figure averaged over three of five risks with the other two saying
            "Not assessed" in the cards directly below, showed the figure and
            nothing else. */}
        {basis && (
          <p className="mt-3 text-[13px] text-desert-muted leading-snug text-center">
            {basis}
          </p>
        )}
      </div>
    );
  };

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <div className="text-center">
          <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-desert-hair mx-auto"></div>
          <p className="mt-4 text-desert-muted">Loading scouting report...</p>
        </div>
      </div>
    );
  }

  if (!report || !player || !match) {
    return (
      <div className="page">
        <h1 className="page-title">Scouting report</h1>
        <p className="page-lede">
          A report reads one player against one club. Choose a player, pick a club that fits,
          and open the report from its card.
        </p>
        <button type="button" className="btn-primary mt-6" onClick={onStart}>Choose a player</button>
      </div>
    );
  }

  const renderExecutiveSummary = () => (
    <div className="space-y-6">
      <div className="panel">
        <div className="mb-4">
          <h2 className="m-0 text-2xl">Assessment</h2>
        </div>
        
        <div>
          <h4 className="font-medium text-desert-muted mb-3">Key findings</h4>
          <ul className="space-y-2">
            {report.executive_summary.key_findings.map((finding: any, i: number) => {
              // Findings arrive as {text, origin}; older reports stored plain
              // strings, and those still render.
              const text = typeof finding === 'string' ? finding : finding?.text
              const origin = typeof finding === 'string' ? null : finding?.origin
              const mark =
                origin === 'estimated' ? 'is-estimated'
                : origin === 'decided' ? 'is-curated'
                : ''
              return (
                <li key={i} className="flex items-start gap-3">
                  <span className="mt-2 w-1 h-1  bg-desert-faint shrink-0" />
                  <span className={`text-desert-muted ${mark}`}>{text}</span>
                </li>
              )
            })}
          </ul>
        </div>

        <div className="mt-6 rounded-lg bg-desert-panel p-4">
          <p className="text-sm text-desert-muted ">{report.executive_summary.executive_statement}</p>
        </div>

        {/* A closing line, not a boxed alert. The verdict already leads the
            report; a tinted panel with a warning icon made the same judgement
            read as a second, separate finding. This says what to do next and
            gets out of the way. */}
        <p className="mt-6 pt-4 border-t border-desert-hair text-desert-muted">
          <span className="text-desert-faint">Next step: </span>
          {report.executive_summary.action}
        </p>
      </div>
    </div>
  );

  const renderStatisticalAnalysis = () => (
    <div className="space-y-6">
      <div className="panel">
        <h2 className="m-0 mb-6 text-2xl">Performance metrics</h2>
        
        {/* An empty list used to render as a titled box with nothing in
            it, and a reader completes that as "no weaknesses". It means one
            of two different things - nothing cleared the threshold, or
            nothing was ranked at all - and the difference is the whole
            point of the section. A centre-back came out with five strengths
            and an empty development box on a source that carries neither
            aerial duels nor blocks. */}
        {(() => {
          const stats = report.statistical_overview;
          const rankeadas = Object.values(
            (stats.position_specific_analysis || {}) as Record<string, any>
          ).reduce(
            (n: number, cat: any) =>
              n +
              Object.values(cat || {}).filter(
                (m: any) => m && m.percentile !== null && m.percentile !== undefined
              ).length,
            0
          );
          const vacio = (umbral: string) =>
            rankeadas === 0
              ? 'Not assessed: nothing this source carries was ranked against a reference population.'
              : `Nothing ${umbral} among the ${rankeadas} metrics Kumü ranked.`;
          const nota = [stats.percentile_basis, stats.metrics_basis]
            .filter(Boolean)
            .join(' ');
          return (
            <>
              <div className="grid-zones gap-6 mb-6">
                <div className="col-span-6 md:col-span-3 rounded-lg bg-desert-panel p-4">
                  <h4 className="font-medium text-desert-sand mb-3">Statistical strengths</h4>
                  {stats.statistical_strengths.length > 0 ? (
                    <ul className="space-y-2">
                      {stats.statistical_strengths.map((strength, i) => (
                        <li key={i} className="text-sm text-desert-sand flex items-start gap-2">
                          <TrendingUp className="w-4 h-4 mt-0.5 flex-shrink-0" />
                          <span>{strength}</span>
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="text-sm text-desert-muted leading-snug">
                      {vacio('at or above the 75th percentile')}
                    </p>
                  )}
                </div>

                <div className="col-span-6 md:col-span-3 rounded-lg bg-flag-wash p-4 rounded-lg">
                  <h4 className="font-medium text-flag mb-3">Areas for development</h4>
                  {stats.statistical_weaknesses.length > 0 ? (
                    <ul className="space-y-2">
                      {stats.statistical_weaknesses.map((weakness, i) => (
                        <li key={i} className="text-sm text-desert-sand flex items-start gap-2">
                          <AlertTriangle className="w-4 h-4 mt-0.5 flex-shrink-0" />
                          <span>{weakness}</span>
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="text-sm text-desert-muted leading-snug">
                      {vacio('below the 40th percentile')}
                    </p>
                  )}
                </div>
              </div>
              {nota && (
                <p className="text-[13px] text-desert-muted mb-6 leading-snug">{nota}</p>
              )}
            </>
          );
        })()}

        <div className="grid-zones gap-4">
          {/* "Insufficient data" used to appear above "Score: 0/100", which
              is the score of a maximally erratic player, and "Direction:
              neutral", which is a verdict. Eighty-five of a hundred and one
              players sit below the gate, so this was the ordinary case. */}
          <div className="col-span-6 sm:col-span-3 rounded-lg bg-desert-panel p-4">
            <div className="text-sm text-desert-muted">Consistency</div>
            {report.statistical_overview.consistency_rating.rating ? (
              <>
                <div className="text-lg font-semibold">
                  {report.statistical_overview.consistency_rating.rating}
                </div>
                <div className="text-sm text-desert-faint">
                  Score: {report.statistical_overview.consistency_rating.score}/100
                </div>
              </>
            ) : (
              <div className="text-lg font-semibold text-desert-muted">
                Not assessed
              </div>
            )}
            {report.statistical_overview.consistency_rating.basis && (
              <p className="text-[13px] text-desert-muted mt-2 leading-snug">
                {report.statistical_overview.consistency_rating.basis}
              </p>
            )}
          </div>
          <div className="col-span-6 sm:col-span-3 rounded-lg bg-desert-panel p-4">
            <div className="text-sm text-desert-muted">Form trajectory</div>
            {report.statistical_overview.form_trajectory.trend ? (
              <>
                <div className="text-lg font-semibold">
                  {report.statistical_overview.form_trajectory.trend}
                </div>
                <div className="text-sm text-desert-faint">
                  Direction: {report.statistical_overview.form_trajectory.direction}
                </div>
              </>
            ) : (
              <div className="text-lg font-semibold text-desert-muted">
                Not assessed
              </div>
            )}
            {report.statistical_overview.form_trajectory.basis && (
              <p className="text-[13px] text-desert-muted mt-2 leading-snug">
                {report.statistical_overview.form_trajectory.basis}
              </p>
            )}
          </div>
        </div>
      </div>
    </div>
  );

  const renderTacticalAnalysis = () => (
    <div className="space-y-6">
      <div className="panel">
        <h2 className="m-0 mb-6 text-2xl">Tactical fit analysis</h2>
        
        <div className="grid-zones gap-6">
          {/* Formation carries no figure. A set-membership test printed with
              a percent sign was the whole defect: 68% of club-position pairs
              came back "100%", because a 4-3-3 contains centre-backs. */}
          <div className="col-span-6 md:col-span-3 [&>div]:h-full">
            {/* Whichever branch the IIFE returns fills the zone, so the
                not-recorded panel ends level with the measured one. As a
                direct grid child it stretched for free; wrapped, it needs
                saying - and it is said once, not per branch. */}
            {(() => {
              const f = report.tactical_analysis.formation_compatibility;
              if (!f.fit) {
                return (
                  <div className="absent">
                    <h3 className="m-0 mb-2 text-base">Formation: not recorded</h3>
                    <p className="text-sm text-desert-muted">{f.note}</p>
                  </div>
                );
              }
              return (
                <div className="rounded-lg bg-desert-panel p-6">
                  <h4 className="label mb-3">Formation</h4>
                  <div className="font-display text-3xl leading-none">{f.fit}</div>
                  <p className="text-sm text-desert-muted mt-3 max-w-read">{f.note}</p>
                  {f.club_needs_position !== null && (
                    <p className="text-[13px] text-desert-faint mt-2">
                      {/* is-curated, like every other declared value: this
                          is the club speaking, not a stand-in Kumu chose so
                          a calculation could run. It was the only use of
                          is-decided in the frontend, which is how a mark the
                          legend never taught ended up on screen. */}
                      <span className="is-curated">
                        {f.club_needs_position
                          ? 'The club declares a need in this position.'
                          : 'The club does not list this position among its needs.'}
                      </span>
                    </p>
                  )}
                </div>
              );
            })()}
          </div>

          <div className="col-span-6 md:col-span-3 [&>div]:h-full">
            {/* Whichever branch the IIFE returns fills the zone, so the
                not-recorded panel ends level with the measured one. As a
                direct grid child it stretched for free; wrapped, it needs
                saying - and it is said once, not per branch. */}
            {(() => {
              const s = report.tactical_analysis.style_compatibility;
              if (s.compatibility_score === null) {
                return (
                  <div className="absent">
                    <h3 className="m-0 mb-2 text-base">Style fit: not assessed</h3>
                    <p className="text-sm text-desert-muted max-w-read">{s.basis}</p>
                  </div>
                );
              }
              // A figure measured over part of the question is marked where
              // the figure is, not in the paragraph under it. 94.3 read as a
              // near-perfect fit while being a score on one of two declared
              // demands, covering 16% of what the club asks — and the sentence
              // saying so sat below the number, where a reader scanning the
              // card never reached it.
              const share = s.demand_share;
              const partial = share !== null && share !== undefined && share < 1;
              return (
                <div className="rounded-lg bg-desert-panel p-6">
                  <h4 className="label mb-3">
                    Style fit{partial ? ', partial' : ''}
                  </h4>
                  <div className="flex items-baseline gap-3 flex-wrap">
                    {/* Marked for where it came from, not for how much it
                        covers. This is a weighted mean over demands the club
                        declared, so it carries the declared mark at 39%
                        coverage and at all of it alike - and partial coverage
                        is already said in words twice beside it, in the
                        heading and in the label to its right.

                        It read as estimated before, which told the reader
                        Kumu invented the figure where the source held
                        nothing. It did not: it measured the part that exists.
                        A dotted mark that sometimes means invented and
                        sometimes means partial is worse than no mark, because
                        it spends the one device carrying the argument.

                        When derived style lands this must follow the origin
                        field instead of assuming a declaration. */}
                    <span className="figure-lg is-curated">
                      {s.compatibility_score.toFixed(1)}
                    </span>
                    {partial && (
                      <span className="label">
                        over {Math.round(share * 100)}% of the demand
                      </span>
                    )}
                  </div>
                  <div className="text-sm text-desert-muted mt-1">
                    out of 100, on the same scale at every club
                  </div>
                  {share !== null && share !== undefined && (
                    <div className="mt-3 pt-3 border-t border-desert-hair">
                      <div className="label">
                        Covers {Math.round(share * 100)}% of this club's declared style
                      </div>
                    </div>
                  )}
                </div>
              );
            })()}
          </div>
        </div>

        {report.tactical_analysis.style_compatibility.basis && (
          <p className="mt-4 max-w-read text-[13px] text-desert-faint">
            {report.tactical_analysis.style_compatibility.basis}
          </p>
        )}

        <div className="mt-6">
          <h3 className="m-0 mb-2 text-base">Player trait</h3>
          <div className="font-display text-xl">
            {report.tactical_analysis.style_compatibility.player_style ?? 'Not assessed'}
          </div>
          {report.tactical_analysis.style_compatibility.player_style_basis && (
            <p className="text-sm text-desert-muted mt-1 max-w-read">
              {report.tactical_analysis.style_compatibility.player_style_basis}
            </p>
          )}
        </div>

        <div className="mt-6">
          <h4 className="font-medium text-desert-muted mb-3">Tactical notes</h4>
          <ul className="space-y-2">
            {report.tactical_analysis.style_compatibility.notes.map((note, i) => (
              <li key={i} className="flex items-start gap-2 text-desert-muted">
                {/* A tick asserts something was checked and holds. A note that
                    says a thing could NOT be assessed gets a dash instead:
                    the icon is a claim too. */}
                {/* No tick at all, though: "23rd percentile" is a reading, and
                    a tick beside it said the player had passed something. */}
                <span aria-hidden="true" className="w-3 mt-0.5 flex-shrink-0 text-desert-faint">
                  {note.toLowerCase().includes('not assessed') ? '–' : '•'}
                </span>
                <span>{note}</span>
              </li>
            ))}
          </ul>
        </div>

        <div className="mt-6 rounded-lg bg-desert-panel p-4">
          <h4 className="font-medium text-desert-sand mb-2">Best tactical role</h4>
          {/* A heading with nothing under it reads as a loading state. When
              the roles cannot be separated, the reason takes the slot. */}
          <p className="text-desert-muted max-w-read">
            {report.tactical_analysis.role_suitability.recommendation
              ?? report.tactical_analysis.role_suitability.basis
              ?? 'Not assessed.'}
          </p>
          
          <div className="mt-4">
            <h5 className="text-sm font-medium text-desert-muted mb-2">Position flexibility</h5>
            <div className="flex flex-wrap gap-2">
              <span className="rounded-md bg-desert-sand px-3 py-1 text-sm font-semibold text-desert-ink">
                {report.tactical_analysis.tactical_flexibility.primary_position}
              </span>
              {report.tactical_analysis.tactical_flexibility.alternative_positions.map((pos, i) => (
                <span key={i} className="rounded-md border border-desert-edge px-3 py-1 text-sm">
                  {pos}
                </span>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );

  const renderPhysicalProfile = () => {
    const athleticData = Object.entries(report.physical_profile.athletic_scores).map(([attr, data]) => ({
      attribute: attr.charAt(0).toUpperCase() + attr.slice(1),
      score: data.score,
      rating: data.rating
    }));

    return (
      <div className="space-y-6">
        {/* Placed first: a scout opening this tab wants to know where the
            player operates before reading reference scores. The athletic
            numbers below are compared against role references rather than
            measured, because tracking data is not in the feed — the map is
            the part of this tab that comes from what actually happened. */}
        <PitchMap
          profile={(player as any)?.spatial_profile ?? (player as any)?.spatialProfile}
          name={player?.name}
        />

        {/* Between the map and the reference scores on purpose: the map
            says where he plays, this says how he moves, and the bars
            below are the only part of the tab compared against anything.
            Renders nothing at all for a player with no clip. */}
        <PoseClip
          externalId={player?.external_id}
          playerName={player?.name}
        />

        <div className="panel">
          <h2 className="m-0 mb-6 text-2xl">Physical & athletic profile</h2>
          
          <div className="grid-zones gap-6">
            <div className="col-span-6 md:col-span-3">
              <h4 className="label mb-4">Athletic attributes</h4>
              {/* A GAP, NOT A ZERO. This chart used to draw three bars from
                  metrics the event feed does not carry, so a tracking-free
                  source produced a full athletic profile out of nothing. The
                  chart and its scoring are untouched underneath: the day a
                  provider sends distance, sprints and speed, the bars appear
                  with no change here. */}
              {athleticData.length === 0 ? (
                <div className="absent">
                  <p className="text-sm text-desert-muted max-w-read">
                    {report.physical_profile.athletic_scores_basis ??
                      'No athletic profile: this source carries no tracking data.'}
                  </p>
                  <p className="label mt-3">Needs: distance · sprints · speed</p>
                </div>
              ) : (
              <ResponsiveContainer width="100%" height={300}>
                <BarChart data={athleticData}>
                  <CartesianGrid stroke="#3A2D20" vertical={false} />
                  <XAxis dataKey="attribute" />
                  <YAxis domain={[0, 100]} />
                  <Tooltip contentStyle={TIP} />
                  <Bar dataKey="score" fill="#5E9BD8" radius={[8, 8, 0, 0]}>
                    {athleticData.map((entry, index) => (
                      <Cell key={`cell-${index}`} fill={
                        entry.score >= 80 ? '#D9743A' :
                        entry.score >= 60 ? '#5E9BD8' :
                        '#A08D75'
                      } />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
              )}
            </div>

            <div className="col-span-6 md:col-span-3">
              <h4 className="label mb-4">Age & development</h4>
              {/* The report states on its own masthead that age is not carried
                  by this source. It then printed "26 · Physical prime · 2 peak
                  years remaining" from the constant that stands in for a
                  missing age — an age-dependent judgement on an age the same
                  page had just declared unknown. */}
              {report.physical_profile.physical_age_analysis.current_age === null ? (
                <div className="absent">
                  <p className="text-sm text-desert-muted max-w-read">
                    {report.physical_profile.physical_age_analysis.basis ??
                      'Age is not carried by this source, so no career-stage judgement is made.'}
                  </p>
                  <p className="label mt-3">Needs: date of birth</p>
                </div>
              ) : (
                <div className="rounded-lg bg-desert-panel p-6">
                  <div className="text-center">
                    <div className="figure">{report.physical_profile.physical_age_analysis.current_age}</div>
                    <div className="label mt-2">years old</div>
                  </div>
                  <div className="mt-4 text-center">
                    <p className="font-medium">{report.physical_profile.physical_age_analysis.development_stage}</p>
                    {report.physical_profile.physical_age_analysis.peak_years_remaining !== null && (
                      <p className="text-sm text-desert-muted mt-2">
                        {report.physical_profile.physical_age_analysis.peak_years_remaining} peak years remaining
                      </p>
                    )}
                  </div>
                </div>
              )}

              {/* "Injury: 0% · Low Risk" reads as a medical clearance. It was
                  an empty table: no age, no history, no workload, so nothing
                  added to the score and nothing is what it reported. */}
              {report.physical_profile.injury_risk_factors.risk_level === null ? (
                <div className="mt-4 absent">
                  <h5 className="label mb-2">Injury risk: not assessed</h5>
                  <p className="text-sm text-desert-muted max-w-read">
                    {report.physical_profile.injury_risk_factors.basis ??
                      'This source carries no age, no injury history and no workload.'}
                  </p>
                </div>
              ) : (
                <div className="mt-4 rounded-lg bg-flag-wash p-4">
                  <h5 className="label text-flag mb-2">Injury risk assessment</h5>
                  <div className="flex items-center justify-between">
                    <span className="text-sm text-flag">Risk level</span>
                    <span className="font-semibold text-flag">{report.physical_profile.injury_risk_factors.risk_level}</span>
                  </div>
                  {report.physical_profile.injury_risk_factors.basis && (
                    <p className="text-[13px] text-flag mt-2">{report.physical_profile.injury_risk_factors.basis}</p>
                  )}
                  {report.physical_profile.injury_risk_factors.mitigation_suggestions.length > 0 && (
                    <div className="mt-3">
                      <p className="text-[13px] text-flag mb-1">Mitigation:</p>
                      <ul className="text-[13px] text-flag space-y-1">
                        {report.physical_profile.injury_risk_factors.mitigation_suggestions.map((suggestion, i) => (
                          <li key={i}>• {suggestion}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                </div>
              )}
            </div>
          </div>
        </div>
      </div>
    );
  };

  const renderMarketAnalysis = () => {
    const tasacion = report.market_analysis.value_assessment
    // No price and no index: there is no section to draw, only the reason.
    // The same move the physical profile makes when a source carries no
    // tracking - the shape of the absence, not a figure derived from a
    // stand-in index of 50.
    if (!tasacion) {
      return (
        <div className="absent max-w-read">
          <h3 className="m-0 mb-2 text-base">Market analysis: not assessed</h3>
          <p className="text-sm text-desert-muted">
            {report.market_analysis.basis
              ?? 'This player has no market value and no performance index to derive one from.'}
          </p>
        </div>
      );
    }

    const proyeccion = report.market_analysis.value_projections
    const roi = report.market_analysis.roi_analysis
    const projectionData = Object.entries(proyeccion ?? {}).map(([year, data]) => ({
      // Labelled in years from today, not ages: the source has no birth
      // dates, so every age here descends from the assumed 26 and would
      // contradict the note that says age is unavailable.
      year: year.replace('year_', 'Year '),
      value: data.value / 1000000,
      change: data.change_pct
    }));

    return (
      <div className="space-y-6">
        <div className="panel">
          <h2 className="m-0 mb-6 text-2xl">Market value analysis</h2>
          
          <div className="grid-zones gap-4 mb-6">
            <div className="col-span-6 md:col-span-2 rounded-lg bg-desert-panel p-4 text-center">
              <div className="figure">{formatCurrency(report.market_analysis.current_market_value)}</div>
              <div className="text-sm text-desert-muted mt-1">Current value</div>
            </div>
            <div className="col-span-6 md:col-span-2 rounded-lg bg-desert-panel p-4 text-center">
              <div className="figure">{tasacion.assessment}</div>
              <div className="text-sm text-desert-muted mt-1">Value assessment</div>
              {/* The verdict compares a Kumu estimate against other Kumu
                  estimates — no observed fee is involved. Saying so is the
                  difference between an analytical construct and a claim about
                  the transfer market. */}
              <div className="text-[13px] text-desert-faint mt-2 leading-snug">
                Kümü estimate against Kümü-valued peers, not observed transfer fees
              </div>
            </div>
            <div className="col-span-6 md:col-span-2 rounded-lg bg-desert-panel p-4 text-center">
              <div className="figure">
                {roi ? formatPercentage(roi.roi_percentage) : '\u2014'}
              </div>
              <div className="text-sm text-desert-muted mt-1">Projected ROI</div>
            </div>
          </div>

          <div className="grid-zones gap-6">
            <div className="col-span-6 lg:col-span-3">
              <h4 className="font-medium text-desert-muted mb-4">Value projections</h4>
              {!proyeccion ? (
                /* The dashed panel this report uses for a figure its source
                   cannot support, rather than a chart of a career Kumu
                   invented. Every band in the projection is an age band. */
                <div className="absent">
                  <p className="text-sm text-desert-muted max-w-read">
                    {report.market_analysis.basis ??
                      'Not projected: this source carries no age for this player.'}
                  </p>
                </div>
              ) : (
              <ResponsiveContainer width="100%" height={250}>
                <LineChart data={projectionData}>
                <CartesianGrid stroke="#3A2D20" vertical={false} />
                 <XAxis dataKey="year" tick={{ fontSize: 12, fill: '#C9B79F' }} stroke="#7A654E" padding={{ left: 12, right: 20 }} />
                 <YAxis tick={{ fontSize: 12, fill: '#C9B79F' }} stroke="#7A654E" width={64} tickFormatter={(v) => formatMoney(v * 1e6).replace('—', '€0')} />
                 <Tooltip contentStyle={TIP} formatter={(value) => formatMoney(Number(value) * 1e6)} />
                 <Line type="monotone" dataKey="value" stroke="#D9743A" strokeWidth={3} dot={{ fill: '#D9743A', r: 6 }} />
               </LineChart>
             </ResponsiveContainer>
             )}
           </div>

           <div className="col-span-6 lg:col-span-3">
             <h4 className="font-medium text-desert-muted mb-4">Financial assessment</h4>
             <div className="space-y-3">
               <div className="rounded-lg bg-desert-panel p-3">
                 <div className="flex justify-between items-center gap-4">
                   <span className="text-desert-muted">vs valued peers</span>
                   <span className="font-medium tabular">
                     {tasacion.vs_comparables ?? '—'}
                   </span>
                 </div>
                 {/* The comparison is against Kumü's own valuations of other
                     players, not against transfers. The row used to be
                     labelled "vs Comparable Transfers" two panels below a
                     caveat saying no observed fee enters any calculation. */}
                 {tasacion.basis && (
                   <p className="mt-2 text-[13px] text-desert-faint">
                     {tasacion.basis}
                   </p>
                 )}
               </div>
               <div className="flex justify-between items-center rounded-lg bg-desert-panel p-3">
                 <span className="text-desert-muted">Breakeven period</span>
                 <span className="font-medium">{roi ? roi.breakeven_period : '\u2014'}</span>
               </div>
               <div className="flex justify-between items-center rounded-lg bg-desert-panel p-3">
                 <span className="text-desert-muted">Risk-adjusted ROI</span>
                 <span className="font-medium">
                   {roi ? formatPercentage(roi.risk_adjusted_roi) : '\u2014'}
                 </span>
               </div>
             </div>
             
             {tasacion.recommendation && (
               <div className="mt-4 p-4 bg-flag-wash rounded-xl">
                 <p className="text-sm text-flag">
                   <span className="font-medium">Recommendation:</span>{' '}
                   {tasacion.recommendation}
                 </p>
               </div>
             )}
           </div>
         </div>
       </div>
     </div>
   );
 };

 const renderComparison = () => (
   <div className="space-y-6">
     <div className="panel">
       <h2 className="m-0 mb-6 text-2xl">Comparative analysis</h2>
       
       <div className="grid-zones gap-6">
         <div className="col-span-6 md:col-span-3 rounded-lg bg-desert-panel p-6">
           <h4 className="font-medium text-desert-sand mb-4">Squad comparison</h4>
           <div className="text-center mb-4">
             <div className="figure">{isNum(report.comparison_analysis.squad_comparison.performance_improvement_pct)
               ? signedPct(report.comparison_analysis.squad_comparison.performance_improvement_pct)
               : (report.comparison_analysis.squad_comparison.performance_improvement ?? 'n/a')}</div>
             <div className="text-sm text-desert-muted mt-1">Performance improvement</div>
           </div>
           <div className="border-t border-desert-hair pt-3 text-center">
             <span className="font-semibold">{report.comparison_analysis.squad_comparison.immediate_impact ?? 'n/a'}</span>
           </div>
          {/* Which group the percentage is measured against: the club's own
              squad when it has one, otherwise database peers. Without this the
              number is ambiguous. */}
          {report.comparison_analysis.squad_comparison.basis && (
            <p className="text-[13px] text-desert-faint mt-3 text-center">
              {report.comparison_analysis.squad_comparison.basis}
            </p>
          )}
          {(report.comparison_analysis.squad_comparison.current_options || []).length > 0 && (
            <div className="mt-3 space-y-1">
              {(report.comparison_analysis.squad_comparison.current_options || []).map((peer) => (
                <div key={peer.name} className="flex justify-between text-[13px] text-desert-muted">
                  <span>{peer.name}</span>
                  <span className="font-medium">{isNum(peer.performance_index) ? peer.performance_index : 'n/a'}</span>
                </div>
              ))}
            </div>
          )}
         </div>
         
         {/* Was "League Standing" over "League Percentile", for a query
             with no league filter in it — the third place the same claim
             was made. The honest sentence was already underneath:
             "Ranks ~4 of 8 STs in database". */}
         <div className="col-span-6 md:col-span-3 rounded-lg bg-desert-panel p-6">
           <h4 className="font-medium text-desert-sand mb-4">Standing among peers</h4>
           <div className="text-center mb-4">
             {/* `!== null` let undefined through to ordinal(), which printed
                 "NaNth". */}
             {isNum(report.comparison_analysis.league_comparison.league_percentile) ? (
               <>
                 <div className="figure">
                   {ordinal(report.comparison_analysis.league_comparison.league_percentile)}
                 </div>
                 <div className="text-sm text-desert-muted mt-1">
                   percentile among same-position players
                 </div>
               </>
             ) : (
               <div className="text-3xl font-bold text-desert-muted">n/a</div>
             )}
           </div>
           <div className="border-t border-desert-hair pt-3 text-center">
             <span className="font-semibold">{report.comparison_analysis.league_comparison.statistical_rank ?? 'n/a'}</span>
           </div>
           {report.comparison_analysis.league_comparison.basis && (
             <p className="text-[13px] text-desert-faint mt-3 text-center">
               {report.comparison_analysis.league_comparison.basis}
             </p>
           )}
         </div>
       </div>

       <div className="mt-6 rounded-lg bg-desert-panel p-4">
         <div className="flex items-center gap-2 mb-2">
           <Target className="w-5 h-5 text-desert-muted" />
           <h4 className="font-medium text-desert-muted">Overall assessment</h4>
         </div>
         <p className="text-desert-muted">{report.comparison_analysis.upgrade_assessment}</p>
       </div>
     </div>
   </div>
 );

 const renderRiskAssessment = () => {
   const riskData = Object.entries(report.risk_assessment.risk_factors).map(([type, data]) => ({
     type: type.replace(/_/g, ' ').replace(/risk/g, ''),
     score: data.score,
     level: data.level,
     // Carried through because a card showing "—" says only that a number is
     // missing. The backend already explains which input was absent; the
     // grid was dropping that sentence on the floor.
     basis: data.basis
   }));

   return (
     <div className="space-y-6">
       <div className="panel">
         <h2 className="m-0 mb-6 text-2xl">Risk assessment</h2>
         
         <div className="mb-6">
           <RiskMeter
             score={report.risk_assessment.risk_score}
             level={report.risk_assessment.overall_risk_level}
             basis={report.risk_assessment.risk_basis}
           />
         </div>

         <p className="text-[13px] text-desert-muted mb-4 max-w-read leading-snug">
           Risk scores are weighted flags on a 0&ndash;100 scale, not
           probabilities. Kumü holds no observed transfers and no injury
           outcomes to calibrate one against, so a score orders these five
           against each other and nothing more.
         </p>

         <div className="grid-zones gap-4 mb-6">
           {riskData.map((risk, i) => {
             /* An unassessed risk is not a severe one.

                Three ternaries keyed on the band - box, band, score - each
                fell through to the loss branch when there was no band, so a
                risk Kumu could not measure was painted in the same red as
                its worst verdict: Injury sat beside a High adaptation risk
                looking exactly like it. Three conditions meant three places
                to remember, and the absent case was forgotten in all three.

                One decision now, so a band that does not exist cannot pick
                up an alarm colour somewhere nobody looked. The absent card
                carries the dashed outline the tactical panels already use
                for the same thing, and no colour at all. */
             const tone = !risk.level
               ? { box: 'border border-dashed border-desert-edge', band: 'text-desert-muted', score: 'text-desert-faint' }
               : risk.level === 'Low'
               ? { box: 'bg-desert-panel', band: 'text-desert-sand', score: 'text-desert-muted' }
               : risk.level === 'Moderate'
               ? { box: 'bg-flag-wash', band: 'text-flag', score: 'text-flag' }
               : { box: 'bg-loss-wash', band: 'text-loss', score: 'text-loss' };
             return (
               <div key={i} className={`col-span-3 md:col-span-2 p-4 rounded-lg ${tone.box}`}>
                 <div className="text-sm font-medium capitalize text-desert-muted">{risk.type}</div>
                 {/* The band leads and the score follows it, rather than a
                     per-cent figure leading and the band explaining it. */}
                 <div className={`text-lg font-bold mt-1 ${tone.band}`}>
                   {risk.level ? `${risk.level} risk` : 'Not assessed'}
                 </div>
                 {typeof risk.score === 'number' && (
                   <div className={`text-[13px] mt-1 tabular ${tone.score}`}>
                     score {Math.round(risk.score)} of 100
                   </div>
                 )}
                 {risk.basis && (
                   <p className="text-[13px] text-desert-muted mt-2 leading-snug">
                     {risk.basis}
                   </p>
                 )}
               </div>
             );
           })}
         </div>

         {report.risk_assessment.mitigation_plan.length > 0 && (
           <div className="rounded-lg bg-desert-panel p-4">
             <h4 className="font-medium text-desert-sand mb-3">Risk mitigation plan</h4>
             <ul className="space-y-2">
               {report.risk_assessment.mitigation_plan.map((action, i) => (
                 <li key={i} className="flex items-start gap-2 text-desert-sand">
                   <Shield className="w-4 h-4 mt-0.5 flex-shrink-0" />
                   <span className="text-sm">{action}</span>
                 </li>
               ))}
             </ul>
           </div>
         )}
       </div>
     </div>
   );
 };

 const renderNegotiationStrategy = () => (
   <div className="space-y-6">
     <div className="panel">
       <h2 className="m-0 mb-6 text-2xl">Negotiation strategy</h2>
       
       {/* Three prices that mean three things. There used to be a separate
           "Maximum Offer" and "Walk-away Price" seven million apart, which is
           a gap where a buyer would neither bid nor leave: they are one number
           seen from either side. The middle tile is now the target, which is
           where these settle.

           These lead the section. A box reading "negotiation position — not
           assessed" sat above them and read as a contradiction: a declared
           absence directly over three precise figures. The figures are not
           what was absent — they come from the valuation, which Kumü has —
           so they go first, and the absence below explains what is missing
           to calibrate them rather than appearing to deny them. */}
       <div className="grid-zones gap-4 mb-3">
         <div className="col-span-6 md:col-span-2 rounded-lg bg-desert-panel p-4 text-center">
           <div className="label">Opening offer</div>
           <div className="figure mt-2">{formatCurrency(report.negotiation_strategy.offer_strategy.opening_offer)}</div>
         </div>
         <div className="col-span-6 md:col-span-2 rounded-lg bg-desert-panel p-4 text-center">
           <div className="label">Target</div>
           <div className="figure mt-2">{formatCurrency(report.negotiation_strategy.offer_strategy.target_offer)}</div>
         </div>
         <div className="col-span-6 md:col-span-2 rounded-lg bg-flag-wash p-4 text-center">
           <div className="label text-flag">Maximum, then walk away</div>
           <div className="figure mt-2 text-flag">{formatCurrency(report.negotiation_strategy.offer_strategy.maximum_offer)}</div>
         </div>
       </div>
       <p className="mb-6 max-w-read text-sm text-desert-muted">
         {report.negotiation_strategy.offer_strategy.basis ??
           'Derived from the assessed value of the player.'}
         {report.negotiation_strategy.negotiation_position.strength === null &&
           ' They are not adjusted for leverage, because none could be read.'}
       </p>

       {/* The score was 50 for every player in the database and the label
           read "Weak", because the scale only went up from a base of 50 and
           every input it reads is absent. A constant is not a position. */}
       {report.negotiation_strategy.negotiation_position.strength === null ? (
         <div className="mb-6 absent">
           <h3 className="m-0 mb-2 text-base">What would sharpen these figures</h3>
           <p className="max-w-read text-sm text-desert-muted">
             {report.negotiation_strategy.negotiation_position.basis ??
               'This source carries none of the facts that decide who holds the cards.'}
           </p>
         </div>
       ) : (
         <div className="mb-6 rounded-lg bg-desert-panel p-4">
           <div className="flex items-center justify-between gap-4 mb-1">
             <span className="label">Negotiation position</span>
             <span className="font-display text-xl font-bold">
               {report.negotiation_strategy.negotiation_position.strength}
             </span>
           </div>
           <div className="text-sm text-desert-muted tabular">
             {report.negotiation_strategy.negotiation_position.score}/100
           </div>
           {report.negotiation_strategy.negotiation_position.basis && (
             <p className="mt-2 text-[13px] text-desert-faint">
               {report.negotiation_strategy.negotiation_position.basis}
             </p>
           )}
         </div>
       )}

       <div className="grid-zones gap-6">
         <div className="col-span-6 md:col-span-3">
           <h4 className="font-medium text-desert-muted mb-3">Timeline</h4>
           <div className="space-y-2">
             <div className="flex items-center gap-3">
               <Calendar className="w-5 h-5 text-desert-faint" />
               <div className="flex-1">
                 <div className="text-sm font-medium">Initial contact</div>
                 <div className="text-sm text-desert-muted">{report.negotiation_strategy.timeline.initial_contact}</div>
               </div>
             </div>
             <div className="flex items-center gap-3">
               <Calendar className="w-5 h-5 text-desert-faint" />
               <div className="flex-1">
                 <div className="text-sm font-medium">First offer</div>
                 <div className="text-sm text-desert-muted">{report.negotiation_strategy.timeline.first_offer}</div>
               </div>
             </div>
             <div className="flex items-center gap-3">
               <Calendar className="w-5 h-5 text-desert-faint" />
               <div className="flex-1">
                 <div className="text-sm font-medium">Negotiation window</div>
                 <div className="text-sm text-desert-muted">{report.negotiation_strategy.timeline.negotiation_window}</div>
               </div>
             </div>
           </div>
           {report.negotiation_strategy.timeline.basis && (
             <p className="mt-3 max-w-read text-[13px] text-desert-faint">
               {report.negotiation_strategy.timeline.basis}
             </p>
           )}
         </div>
         
         <div className="col-span-6 md:col-span-3">
           <h4 className="font-medium text-desert-muted mb-3">Key tactics</h4>
           <ul className="space-y-2">
             {report.negotiation_strategy.tactics.map((tactic, i) => (
               <li key={i} className="flex items-start gap-2">
                 <ChevronRight className="w-4 h-4 text-desert-faint mt-0.5 flex-shrink-0" />
                 <span className="text-sm text-desert-muted">{tactic}</span>
               </li>
             ))}
           </ul>
         </div>
       </div>

       <div className="mt-6 grid-zones gap-4">
         {report.negotiation_strategy.negotiation_position.factors.map((factor, i) => (
           <div key={i} className="col-span-6 md:col-span-3 flex items-center gap-2 rounded-lg bg-desert-panel p-3">
             <Check className="w-5 h-5 text-desert-clay flex-shrink-0" />
             <span className="text-sm text-desert-muted">{factor}</span>
           </div>
         ))}
       </div>
     </div>
   </div>
 );

 const renderContent = () => {
   switch (activeSection) {
     case 'executive': return renderExecutiveSummary();
     case 'statistical': return renderStatisticalAnalysis();
     case 'tactical': return renderTacticalAnalysis();
     case 'physical': return renderPhysicalProfile();
     case 'market': return renderMarketAnalysis();
     case 'comparison': return renderComparison();
     case 'risk': return renderRiskAssessment();
     case 'negotiation': return renderNegotiationStrategy();
     default: return null;
   }
 };

 return (
   <div className="page">
     {/* Masthead. A sporting director opens this to answer one question —
        does this player fit, and can I defend saying so — so the name, the
        destination and the verdict come first, and the reading rules sit
        beside them rather than in a footnote nobody gets to. */}
    <header className="mb-10">
      <div className="flex flex-wrap items-start justify-between gap-6 pb-6 border-b border-desert-hair">
        <div className="min-w-0">
          <h1 className="page-title">
            {report.report_metadata.player_name}
          </h1>
          <div className="mt-2 flex flex-wrap items-center gap-2 text-desert-muted">
            <span className="text-sm">Assessed for</span>
            {clubs.length > 0 ? (
              <select
                value={String(report.report_metadata.team_id ?? '')}
                onChange={(e) => regenerateForTeam(e.target.value)}
                disabled={switchingTeam}
                className="h-10 px-2.5 text-sm disabled:opacity-60"
                title="Run this report against another club"
              >
                {clubs.map((c: any) => (
                  <option key={c.id} value={String(c.id)}>{c.name}</option>
                ))}
              </select>
            ) : (
              <span className="text-desert-sand">{report.report_metadata.team_name}</span>
            )}
            {switchingTeam && (
              <span className="text-sm text-desert-faint">regenerating…</span>
            )}
          </div>
          <p className="mt-2 text-sm text-desert-faint">
            {new Date(report.report_metadata.generated_date).toLocaleDateString()}
            {report.report_metadata.data_coverage &&
              ` · ${report.report_metadata.data_coverage.available_fields} of ${report.report_metadata.data_coverage.total_fields} data sources available`}
          </p>
        </div>

        <div className="flex flex-wrap items-start gap-x-10 gap-y-5">
          <div>
            <div className="figure">
              {report.executive_summary?.match_score != null
                ? `${Number(report.executive_summary.match_score).toFixed(1)}%`
                : '—'}
            </div>
            <div className="text-[13px] text-desert-faint mt-1">Match compatibility</div>
            {report.executive_summary?.recommendation ? (
              <div className="text-[13px] font-semibold mt-0.5">
                {report.executive_summary.recommendation.toLowerCase()}
              </div>
            ) : (
              /* The dash above says there is no verdict; this says why. A
                 figure that goes blank without a reason reads as a bug, and
                 the reader cannot tell "nobody scored this" from "the score
                 is being computed". */
              report.executive_summary?.basis && (
                <div className="text-[13px] text-desert-faint mt-0.5 max-w-read">
                  {report.executive_summary.basis}
                </div>
              )
            )}
          </div>
          <div>
            <div className="figure">
              {report.executive_summary?.overall_percentile != null
                ? report.executive_summary.overall_percentile
                : '—'}
            </div>
            {/* Not a league percentile. `_positional_percentile` ranks
                against every same-position player Kumü holds, with no league
                filter, and calling it a league figure is what let the
                executive sentence name the assessing club's competition. */}
            <div className="text-[13px] text-desert-faint mt-1">
              Positional percentile
            </div>
          </div>
          <button
            onClick={handleDownloadPdf}
            disabled={downloadingPdf}
            className="btn-quiet flex items-center gap-2 disabled:opacity-60
                       disabled:cursor-not-allowed mt-2"
          >
            <Download className="w-4 h-4" />
            {downloadingPdf ? "Generating…" : "Export PDF"}
          </button>
        </div>
      </div>

      {/* The legend for the marks used throughout. Stated once, here, so the
          figures below can carry their origin without repeating a caveat. */}
      <div className="mt-5 flex flex-wrap gap-x-8 gap-y-2 text-[13px] text-desert-muted">
        <span><span className="is-measured font-medium">Measured</span> from match events</span>
        <span><span className="is-estimated font-medium">Estimated</span> by Kumü where the source carries nothing</span>
        <span><span className="is-curated font-medium">Decided</span> in advance and replaced as data arrives</span>
      </div>
      {/* Derived, not written once. This paragraph used to be fixed prose
          asserting four things about "this source", and the first of them —
          that age is not carried — printed directly above a finding reading
          "Age 22, outside the usual peak window". The backend now reports
          only the gaps this player and this club actually have, so a caveat
          here means something is missing rather than that a sentence exists. */}
      {/* A cached report is a figure Kumü stood behind at some past moment,
          not necessarily the one it would give now. The A-League anchor
          changed by an order of magnitude in an afternoon. */}
      {cachedAt !== null && (
        <p className="mt-3 max-w-read text-sm">
          <span className="is-curated">
            Shown from your last run, {new Date(cachedAt).toLocaleString()}.
            Pick a club above to generate it again.
          </span>
        </p>
      )}

      {/* Which yardsticks these numbers are relative to. An index is a
          position among peers and a fee is an index times an anchor, so
          neither means anything without the thing it was measured against
          — and both have moved: the reference population went from 307 to
          335 in a day, and the A-League anchor from €30M to €2.5M. */}
      {(() => {
        const b = report.basis
        if (!b) {
          return (
            <p className="mt-3 max-w-read text-sm text-desert-muted">
              <span className="is-curated">
                This report predates Kumü recording what its figures were
                measured against, so it cannot say which reference
                population or market anchor produced them.
              </span>
            </p>
          )
        }
        const ref = b.index_reference
        const fee = b.fee_anchor
        const partes: string[] = []
        if (b.provider) {
          // The one thing Kumü never said. It marks every figure as
          // measured, estimated or decided, and named the provider in
          // exactly one panel, for the seven players who have a clip.
          partes.push(
            `Data from ${providerName(b.provider)}`
          )
        }
        if (ref?.population) {
          partes.push(
            `Index scaled against ${ref.population} players` +
            (ref.peers ? `, ${ref.peers} in this position` : '') +
            (ref.as_of ? `, as of ${ref.as_of}` : '')
          )
        } else if (b.index_scaled === false) {
          partes.push('Index not scaled: too few peers in this position')
        }
        if (fee?.market) {
          partes.push(
            `fees in the ${marketName(fee.market)} market ` +
            `(${fee.source === 'curated' ? 'curated' : 'measured'} anchor)`
          )
        }
        if (!partes.length) return null
        return (
          <p className="mt-3 max-w-read text-sm text-desert-muted">
            {partes.join(' · ')}.
          </p>
        )
      })()}

      {/* Beside the source notes rather than under the figure: this says
          what the headline percentage rests on, and the column holding that
          percentage is four words wide. */}
      {report.executive_summary?.verdict_basis && (
        <p className="mt-4 max-w-read rounded-lg bg-flag-wash p-4 text-flag">
          {report.executive_summary.verdict_basis}
        </p>
      )}

      {report.executive_summary?.match_basis && (
        <p className="mt-3 max-w-read text-sm text-desert-muted leading-relaxed">
          {report.executive_summary.match_basis}
        </p>
      )}

      {report.source_notes && report.source_notes.length > 0 && (
        <p className="mt-3 max-w-read text-sm text-desert-muted leading-relaxed">
          {report.source_notes.join(' ')}
        </p>
      )}
    </header>

     <div className="grid-zones gap-8">
       {/* Sidebar Navigation */}
       <div className="col-span-6 lg:col-span-1">
         {/* A document's contents, not a toolbar. Nine labelled sections do
             not need nine icons competing with the report beside them; a rule
             marking the current one is enough to say where the reader is. */}
         <nav aria-label="Report sections" className="flex gap-1 overflow-x-auto pb-1 lg:sticky lg:top-24 lg:flex-col lg:overflow-visible">
           {sections.map((section) => (
             <button
               key={section.id}
               onClick={() => setActiveSection(section.id)}
               aria-current={activeSection === section.id ? 'true' : undefined}
               className={`min-h-[40px] shrink-0 whitespace-nowrap rounded-md px-3 text-left transition-colors lg:whitespace-normal ${
                 activeSection === section.id
                   ? 'bg-desert-panel font-semibold text-desert-sand'
                   : 'text-desert-muted hover:text-desert-sand'
               }`}
             >
               <span className="text-sm">{section.name}</span>
             </button>
           ))}
         </nav>
       </div>

       {/* Main Content */}
       <div className="col-span-6 lg:col-span-5">
         {renderContent()}
       </div>
     </div>
   </div>
 );
};

export default ScoutingReport;
