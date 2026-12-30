'use client'
import React, { useEffect, useMemo, useRef, useState } from 'react'
import { ExternalLink, X } from 'lucide-react'
import { DIRECTION, PRESS, PRESS_CHECKED, shortDate, type PressItem } from '@/lib/press'

/**
 * The press file at the foot of the dashboard. Cards open a dossier that sets
 * the story beside what Kümü holds on the player. See lib/press for where the
 * headlines come from; the copy here must never call them live.
 */
type Props = { players: any[]; onSelectPlayer: (p: any) => void }

export const Terms: React.FC<{ terms: PressItem['terms'] }> = ({ terms }) => (
  <span className="flex flex-wrap gap-x-4 gap-y-1 text-[13px] text-desert-muted">
    {terms.map(([label, d]) => (
      <span key={label} className="inline-flex items-center gap-1.5">
        <span className={`text-[10px] ${DIRECTION[d].cls}`} aria-hidden>{DIRECTION[d].mark}</span>
        {label}<span className="sr-only"> {DIRECTION[d].word}</span>
      </span>
    ))}
  </span>
)

const PressFilter: React.FC<Props> = ({ players, onSelectPlayer }) => {
  const [who, setWho] = useState('')
  const [open, setOpen] = useState<PressItem | null>(null)
  const dialog = useRef<HTMLDialogElement>(null)

  const names = useMemo(() => Array.from(new Set(PRESS.map((n) => n.player))), [])
  const items = who ? PRESS.filter((n) => n.player === who) : PRESS
  const subject = open ? players.find((p) => p.name === open.player) : null

  useEffect(() => {
    const d = dialog.current
    if (!d) return
    if (open && !d.open) d.showModal()
    if (!open && d.open) d.close()
  }, [open])

  // The sidebar ticker opens a story here.
  useEffect(() => {
    const onOpen = (e: Event) => setOpen(PRESS.find((n) => n.id === (e as CustomEvent).detail) ?? null)
    window.addEventListener('kumu-open-press', onOpen)
    return () => window.removeEventListener('kumu-open-press', onOpen)
  }, [])

  return (
    <section className="section">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h2 className="m-0 text-2xl">In the press</h2>
          <p className="mt-1.5 max-w-read text-sm text-desert-muted">
            Headlines about players in this population, and what each would touch in a deal.
            Chosen by hand on {shortDate(PRESS_CHECKED)}. This is not a live feed.
          </p>
        </div>
        <div className="seg" role="group" aria-label="Filter headlines by player">
          {['', ...names].map((n) => (
            <button key={n || 'all'} type="button" className="seg-item" aria-pressed={who === n} onClick={() => setWho(n)}>
              {n ? n.split(' ').slice(-1)[0] : 'All'}
            </button>
          ))}
        </div>
      </div>

      <ul className="mt-5 grid grid-cols-1 gap-x-10 lg:grid-cols-2">
        {items.map((n) => (
          <li key={n.id} className="border-t border-desert-hair">
            <button type="button" onClick={() => setOpen(n)} className="group block w-full py-4 text-left">
              <span className="block text-[13px] text-desert-faint">{n.source}, {shortDate(n.published)}</span>
              <span className="mt-1 block text-[1.0625rem] font-semibold leading-snug group-hover:text-desert-clay">{n.head}</span>
              <span className="mt-2 block"><Terms terms={n.terms} /></span>
            </button>
          </li>
        ))}
      </ul>

      <dialog ref={dialog} onClose={() => setOpen(null)}
        onClick={(e) => { if (e.target === dialog.current) setOpen(null) }}
        className="press-dialog m-0 ml-auto h-dvh max-h-none w-full max-w-[480px] bg-desert-surface p-0 text-desert-sand">
        {open && (
          <div className="flex min-h-full flex-col gap-6 p-6">
            <div className="flex items-start justify-between gap-4">
              <p className="m-0 pt-2 text-sm text-desert-muted">{open.source}, {shortDate(open.published)}</p>
              <button type="button" onClick={() => setOpen(null)} aria-label="Close"
                className="grid h-11 w-11 shrink-0 place-items-center rounded-md text-desert-muted hover:bg-desert-panel hover:text-desert-sand">
                <X className="h-5 w-5" aria-hidden />
              </button>
            </div>
            <div>
              <h2 className="m-0 text-2xl leading-tight">{open.head}</h2>
              <p className="mt-3 text-desert-muted">{open.summary}</p>
              <a href={open.link} target="_blank" rel="noopener noreferrer" className="link mt-3 inline-flex items-center gap-1.5">
                Read at {open.source} <ExternalLink className="h-4 w-4" aria-hidden />
              </a>
            </div>
            <div className="rounded-lg bg-desert-panel p-4">
              <h3 className="m-0 text-base">What it would touch in a deal</h3>
              <p className="mb-3 mt-2">{open.effect}</p>
              <Terms terms={open.terms} />
              <p className="mt-3 text-[13px] text-desert-faint">An editor’s note. It does not change the index or any fit.</p>
            </div>
            {subject && (
              <div>
                <h3 className="m-0 text-base">What Kümü holds on {open.player}</h3>
                <div className="mt-3 flex gap-8">
                  <div><div className="figure">{subject.performanceIndex?.value?.toFixed(1) ?? '—'}</div><div className="label mt-1">Performance index</div></div>
                  <div><div className="figure">{subject.position}</div><div className="label mt-1">Position</div></div>
                </div>
                <p className="mt-3 text-sm text-desert-muted">
                  Measured in {subject.performance_history?.length ?? 0} matches at the 2022 World Cup, so the story is newer than the data.
                </p>
                <button type="button" className="btn-quiet mt-4" onClick={() => { setOpen(null); onSelectPlayer(subject) }}>Show on the pitch</button>
              </div>
            )}
          </div>
        )}
      </dialog>
    </section>
  )
}

export default PressFilter
