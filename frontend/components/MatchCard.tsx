'use client'
import React from 'react';
import { Eye } from 'lucide-react';
import { Match } from '@/types';
import { formatMoney } from '@/lib/money';

/**
 * One club's fit with a player, shaped for comparison against the cards
 * beside it.
 *
 * The four components used to sit in four differently coloured boxes — green,
 * blue, amber, violet. They are the same kind of figure on the same scale, so
 * four colours encoded nothing and simply competed; and a reader scanning six
 * clubs had to re-read each box to find the one component he cared about.
 * Aligned rows with a shared baseline let him run his eye down the column
 * instead.
 */

const COMPONENTS = [
  ['Tactical', 'tactical'],
  ['Performance', 'performance'],
  ['Financial', 'financial'],
  ['Growth', 'growth'],
] as const;

const MatchCard: React.FC<{
  match: Match;
  isSelected: boolean;
  onClick: () => void;
  onViewReport: () => void;
}> = ({ match, isSelected, onClick, onViewReport }) => {
  // The offer arrives in euros. It used to be multiplied by a million before
  // being divided by one, which printed "€25000000.0M".
  const money = (v: number) =>
    formatMoney(v);

  return (
    <div
      onClick={onClick}
      className={`flex cursor-pointer flex-col rounded-xl bg-desert-surface p-5 transition-shadow ${
        isSelected ? 'ring-2 ring-desert-clay' : 'hover:ring-1 hover:ring-desert-edge'
      }`}
    >
      <div className="flex items-baseline justify-between gap-4">
        <div className="min-w-0">
          <h3 className="font-display text-xl text-desert-sand leading-tight truncate">
            <button type="button" aria-expanded={isSelected} className="max-w-full truncate text-left">{match.team.name}</button>
          </h3>
          <p className="text-sm text-desert-muted">{match.team.league}</p>
        </div>
        <div className="text-right shrink-0">
          <div className="figure">
            {match.score.overall.toFixed(1)}
          </div>
          <div className="label mt-1">Fit</div>
        </div>
      </div>

      <div className="mt-4 space-y-1.5">
        {COMPONENTS.map(([label, key]) => {
          const v = match.score[key];
          // A component nobody could measure is a dash and an empty track,
          // not a zero-length bar: a bar at 0% reads as "measured, and bad".
          const medido = typeof v === 'number' && Number.isFinite(v);
          return (
            <div key={key} className="flex items-center gap-3 text-sm">
              <span className="w-[92px] shrink-0 text-desert-muted">{label}</span>
              <span className={`flex-1 h-2 ${medido ? 'rounded-r-[4px] bg-desert-panel' : 'border-b border-dashed border-desert-edge'}`}>
                {medido && (
                <span
                  className="bar-a block"
                  style={{ width: `${Math.max(0, Math.min(100, v))}%` }}
                />
                )}
              </span>
              {/* One decimal, because that is the resolution these components
                  actually have. Rounded to whole numbers, Manchester City's
                  growth of 49.2 and Barcelona's 48.9 both printed "49" and the
                  card erased the only difference the component produces: the
                  two clubs' expected levels differ by one point and that is
                  precisely what this is meant to show. */}
              <span className="w-10 text-right tabular">
                {medido ? v.toFixed(1) : '—'}
              </span>
            </div>
          );
        })}
        {/* The overall figure above reads the same whether it averaged four
            components or one, so the card says which it was. Named rather
            than counted: a fit computed without financial fit is a
            different claim from one computed without growth. */}
        {(() => {
          const ausentes = COMPONENTS
            .filter(([, key]) => !(typeof match.score[key] === 'number'
                                   && Number.isFinite(match.score[key] as number)))
            .map(([label]) => label.toLowerCase());
          if (ausentes.length === 0) return null;
          return (
            <p className="text-[13px] text-desert-faint pt-1 leading-snug">
              Read on {COMPONENTS.length - ausentes.length} of {COMPONENTS.length}{' '}
              components; {ausentes.join(' and ')} could not be measured.
            </p>
          );
        })()}
      </div>

      {isSelected && (
        <div className="mt-5 pt-4 border-t border-desert-hair flex flex-wrap items-end justify-between gap-4">
          <div>
            <p className="text-[13px] text-desert-faint">Recommended offer</p>
            {match.offer.recommended > 0 ? (
              <>
                {/* Marked as an estimate: no observed fee enters this figure. */}
                <p className="font-display text-xl font-semibold tabular is-estimated">
                  {money(match.offer.recommended)}
                </p>
                <p className="text-[13px] text-desert-faint tabular">
                  range {money(match.offer.min)} – {money(match.offer.max)}
                </p>
              </>
            ) : (
              <p className="max-w-[24ch] text-sm text-desert-muted">
                None: Kümü has no price for him and nothing to estimate one from.
              </p>
            )}
          </div>
          <button
            onClick={(e) => { e.stopPropagation(); onClick(); onViewReport(); }}
            className="btn-primary flex items-center gap-2 shrink-0"
          >
            <Eye className="w-4 h-4" />
            View report
          </button>
        </div>
      )}
    </div>
  );
};

export default MatchCard;
