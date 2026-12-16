'use client'
import { useState, useEffect, useRef } from 'react'

type Term = [string, 'up' | 'down' | 'watch']
type NewsItem = {
  id: number; player: string; idx: string; pos: string; club: string
  src: string; key: string; time: string; link: string
  head: string; ctx: string; impact: string; terms: Term[]
}

// Headlines are real (pulled from the web); the fit read is Kümü's. A live feed
// would replace this seed; premium wires (The Athletic, Opta) need a licence.
const NEWS: NewsItem[] = [
  { id: 1, player: 'Bruno Fernandes', idx: '91.9', pos: 'RW', club: 'Man United', src: 'ESPN', key: 'espn', time: '2d',
    link: 'https://www.espn.com/soccer/player/_/id/124091/Bruno-Fernandes',
    head: 'Bruno Fernandes masterclass adds pressure for Man United to keep him amid rebuild',
    ctx: 'A standout display adds to the case for United to hold onto their captain through the rebuild.',
    impact: 'Peak form plus a club that won’t sell pushes his market anchor up and his availability down — the matcher should penalise him as a buy target.',
    terms: [['Market anchor', 'up'], ['Availability', 'down'], ['Form', 'up']] },
  { id: 2, player: 'Bruno Fernandes', idx: '91.9', pos: 'RW', club: 'Man United', src: 'ESPN', key: 'espn', time: '11d',
    link: 'https://www.espn.com/soccer/player/_/id/124091/Bruno-Fernandes',
    head: 'Transfer rumours: Galatasaray eye a move for Fernandes',
    ctx: 'A concrete suitor emerges, testing United’s stance on their captain.',
    impact: 'A named buyer is a price signal — availability ticks up and the anchor band widens for a deal.',
    terms: [['Availability', 'up'], ['Market anchor', 'watch']] },
  { id: 3, player: 'Joshua Kimmich', idx: '92.8', pos: 'CDM', club: 'Bayern Munich', src: 'Flashscore', key: 'flashscore', time: '5d',
    link: 'https://www.flashscore.com/news/kimmich-joshua/MkMrkZLcnZdPEiqF',
    head: 'Kimmich extends Bayern deal to 2029, ending transfer speculation',
    ctx: 'Bayern tie down their captain, shutting the door on a move for years.',
    impact: 'Availability drops to near zero until 2029 — drop him as a transfer target, keep him as a benchmark for the position.',
    terms: [['Availability', 'down'], ['League strength', 'watch']] },
  { id: 4, player: 'Joshua Kimmich', idx: '92.8', pos: 'CDM', club: 'Bayern Munich', src: 'Goal', key: 'goal', time: '1w',
    link: 'https://www.goal.com/en/player/j-kimmich/news/97nv3y9z2ajz6b4ynoo0jn3kl',
    head: 'Germany captain ruled out of World Cup qualifier with ankle injury',
    ctx: 'An ankle knock in training sidelines him for the Luxembourg qualifier.',
    impact: 'A short-term form and availability risk — the fit’s confidence should dip until he is back and sharp.',
    terms: [['Form', 'down'], ['Availability', 'down']] },
  { id: 5, player: 'Lionel Messi', idx: '98.4', pos: 'ST', club: 'Inter Miami', src: 'Goal', key: 'goal', time: '3d',
    link: 'https://www.goal.com/en/player/l-messi/news/c5ryhn04g9goikd0blmh83aol',
    head: 'Messi contract update: ‘final details’ being thrashed out',
    ctx: 'Inter Miami close on fresh terms for the Argentine.',
    impact: 'Age (— in Kümü) plus a short deal widen the market-anchor uncertainty for any buyer reading the fit.',
    terms: [['Market anchor', 'watch'], ['Age', 'watch']] },
  { id: 6, player: 'Lionel Messi', idx: '98.4', pos: 'ST', club: 'Inter Miami', src: 'Goal', key: 'goal', time: '1w',
    link: 'https://www.goal.com/en/player/l-messi/news/c5ryhn04g9goikd0blmh83aol',
    head: 'Messi & Antonela ‘constantly talking’ about a Barcelona return',
    ctx: 'The forward keeps the door open to a romantic Camp Nou return.',
    impact: 'A destination signal — it would reset league-strength and the market anchor if a move ever lands.',
    terms: [['Destination', 'watch'], ['League strength', 'watch']] },
  { id: 7, player: 'Kylian Mbappé', idx: '95.5', pos: 'LW', club: 'Real Madrid', src: 'Goal', key: 'goal', time: '2w',
    link: 'https://www.goal.com/en/player/k-mbappe/news',
    head: 'Mbappé’s ‘longevity’ to match Ronaldo & Messi questioned',
    ctx: 'Pundits debate whether his peak will stretch the way the two GOATs’ did.',
    impact: 'A longevity narrative — it feeds the fit’s growth term and the resale side of the anchor, not today’s output.',
    terms: [['Growth', 'watch']] },
]

const SOURCES = [
  { key: 'all', label: 'All sources' },
  { key: 'espn', label: 'ESPN' },
  { key: 'goal', label: 'Goal' },
  { key: 'flashscore', label: 'Flashscore' },
  { key: 'athletic', label: 'The Athletic', locked: true },
  { key: 'opta', label: 'Opta', locked: true },
  { key: 'ffrance', label: 'France Football', locked: true },
]

const mark = (d: Term[1]) => (d === 'up' ? '▲' : d === 'down' ? '▼' : '●')
const termCls = (d: Term[1]) =>
  d === 'up' ? 'border-[#2bbf4a]/35 text-[#2bbf4a]'
    : d === 'down' ? 'border-[#e5655a]/35 text-[#e5655a]'
      : 'border-desert-hair text-desert-muted'

export default function PressFilter() {
  const [active, setActive] = useState('all')
  const [win, setWin] = useState(0)
  const [dossier, setDossier] = useState<NewsItem | null>(null)
  const pausedRef = useRef(false)
  const dossierRef = useRef(false)
  const poolLenRef = useRef(0)

  const pool = active === 'all' ? NEWS : NEWS.filter((n) => n.key === active)
  poolLenRef.current = pool.length
  const visible = Math.min(4, pool.length)

  useEffect(() => { setWin(0) }, [active])
  useEffect(() => {
    if (typeof window !== 'undefined' && window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
    const t = setInterval(() => {
      if (pausedRef.current || dossierRef.current || poolLenRef.current <= 4) return
      setWin((w) => w + 1)
    }, 3600)
    return () => clearInterval(t)
  }, [])

  const open = (item: NewsItem) => { dossierRef.current = true; setDossier(item) }
  const close = () => { dossierRef.current = false; setDossier(null) }

  return (
    <section className="mt-8 border-t border-desert-hair pt-7">
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <div>
          <h2 className="m-0 font-display text-2xl text-desert-sand">In the press</h2>
          <div className="text-[13px] text-desert-muted">Live headlines, filtered to your players — today’s and the ones to come.</div>
        </div>
        <div className="ml-auto max-w-[330px] rounded-lg border border-desert-hair bg-desert-surface px-3 py-2 text-[11px] text-desert-muted">
          <b className="text-desert-sand">Headlines</b> are real, pulled from the web. <b className="text-desert-sand">Fit impact</b> is Kümü’s read. Premium wires (The Athletic, Opta) need a licence — shown locked.
        </div>
      </div>

      <div className="mb-4 flex flex-wrap gap-1.5">
        {SOURCES.map((s) =>
          s.locked ? (
            <span key={s.key} title="Premium wire — needs a licence"
              className="inline-flex cursor-not-allowed items-center gap-1.5 rounded-full border border-desert-hair px-3 py-1 text-[12px] text-desert-muted opacity-50">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} className="h-3 w-3"><rect x="5" y="11" width="14" height="10" rx="2" /><path d="M8 11V7a4 4 0 0 1 8 0v4" /></svg>
              {s.label} · licence
            </span>
          ) : (
            <button key={s.key} type="button" onClick={() => setActive(s.key)}
              className={`rounded-full border px-3 py-1 text-[12px] transition-colors ${active === s.key ? 'border-desert-clay/40 bg-desert-clay/10 text-desert-sand' : 'border-desert-hair text-desert-muted hover:text-desert-sand'}`}>
              {s.label}
            </button>
          )
        )}
      </div>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4"
        onMouseEnter={() => { pausedRef.current = true }}
        onMouseLeave={() => { pausedRef.current = false }}>
        {Array.from({ length: visible }).map((_, i) => {
          const item = pool[(win + i) % pool.length]
          return (
            <button key={`${item.id}-${i}`} type="button" onClick={() => open(item)}
              className="press-fade flex cursor-pointer flex-col gap-2 rounded-xl border border-desert-hair bg-desert-surface p-4 text-left transition-colors hover:border-desert-clay/40">
              <div className="flex items-center gap-2 text-[11px] text-desert-muted">
                <span className="font-semibold text-desert-clay">{item.src}</span>
                <span className="ml-auto">{item.time}</span>
              </div>
              <h3 className="m-0 line-clamp-3 text-[14px] font-semibold leading-snug text-desert-sand">{item.head}</h3>
              <div className="mt-auto flex items-center gap-2 text-[12px] text-desert-muted">
                <span className="rounded-md border border-desert-hair bg-desert-sunk px-1.5 py-0.5 text-[11.5px] font-bold tabular-nums text-desert-sand">{item.idx}</span>
                <span className="rounded border border-desert-hair px-1.5 text-[10px]">{item.pos}</span>
                {item.player} · {item.club}
              </div>
            </button>
          )
        })}
      </div>
      <div className="mt-2.5 text-center text-[11px] text-desert-faint">Headlines rotate automatically · hover to pause · click one to open its dossier</div>

      {dossier && (
        <div className="fixed inset-0 z-50 flex justify-end bg-black/70" onClick={close}>
          <aside className="h-full w-[min(460px,100%)] overflow-auto border-l border-desert-hair bg-desert-surface p-6"
            onClick={(e) => e.stopPropagation()}>
            <button type="button" onClick={close} aria-label="Close"
              className="float-right grid h-8 w-8 place-items-center rounded-lg border border-desert-hair text-desert-muted">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} className="h-4 w-4"><path d="M18 6 6 18M6 6l12 12" /></svg>
            </button>
            <div className="mb-2.5 text-[11.5px] text-desert-muted"><span className="font-semibold text-desert-clay">{dossier.src}</span> · {dossier.time} ago</div>
            <h2 className="m-0 text-[21px] font-bold leading-tight text-desert-sand">{dossier.head}</h2>
            <div className="my-3.5 flex items-center gap-2.5 text-[13px] text-desert-muted">
              <span className="rounded-md border border-desert-hair bg-desert-sunk px-2 py-0.5 text-[13px] font-bold tabular-nums text-desert-sand">{dossier.idx}</span>
              <span className="rounded border border-desert-hair px-1.5 text-[11px]">{dossier.pos}</span>
              {dossier.player} · {dossier.club}
            </div>
            <p className="my-3.5 border-l-2 border-desert-hair pl-3 text-[13.5px] leading-relaxed text-desert-sand">{dossier.ctx}</p>
            <div className="mt-4 rounded-xl border border-desert-hair bg-desert-sunk p-3.5">
              <div className="mb-2.5 flex items-center gap-1.5 font-label text-[11px] uppercase tracking-[0.12em] text-desert-clay">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} className="h-3.5 w-3.5"><circle cx="12" cy="12" r="9" /><path d="m8 12 3 3 5-6" /></svg>
                Fit impact — Kümü&apos;s read
              </div>
              <div className="mb-3 text-[13.5px] leading-relaxed text-desert-sand">{dossier.impact}</div>
              <div className="flex flex-wrap gap-2">
                {dossier.terms.map(([label, dir], i) => (
                  <span key={i} className={`inline-flex items-center gap-1.5 rounded-lg border bg-desert-surface px-2.5 py-1 text-[12px] ${termCls(dir)}`}>
                    <span className="font-bold">{mark(dir)}</span>{label}
                  </span>
                ))}
              </div>
            </div>
            <div className="mt-4 flex items-start gap-2 text-[11.5px] text-desert-faint">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} className="mt-0.5 h-3.5 w-3.5 shrink-0 text-desert-muted"><circle cx="12" cy="12" r="10" /><path d="M12 8v4M12 16h.01" /></svg>
              The headline and summary come from the source. The fit reading is Kümü’s — it moves the engine’s own terms (anchor, availability, league strength, form, growth), never the source’s words.
            </div>
            <a href={dossier.link} target="_blank" rel="noopener"
              className="mt-4 inline-flex items-center gap-1.5 text-[13px] font-semibold text-desert-clay hover:underline">
              Read at {dossier.src}
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} className="h-3.5 w-3.5"><path d="M7 17 17 7M8 7h9v9" /></svg>
            </a>
          </aside>
        </div>
      )}
    </section>
  )
}
