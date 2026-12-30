'use client'
import { useState, useEffect, useRef, type ReactNode } from 'react'
import { api } from '@/lib/api'
import { PRESS, shortDate } from '@/lib/press'
import { Terms } from './PressFilter'
import { LayoutGrid, Search, FileText, BarChart3, TrendingUp, Shield, Upload, Menu, X } from 'lucide-react'

interface ShellProps {
  activeView: string
  setActiveView: (v: string) => void
  onSearchPick: (player: any) => void
  children: ReactNode
}

const NAV = [
  { id: 'dashboard', name: 'Dashboard', Icon: LayoutGrid },
  { id: 'matching', name: 'Player matching', Icon: Search },
  { id: 'report', name: 'Scouting report', Icon: FileText },
  { id: 'analytics', name: 'Comparison', Icon: BarChart3 },
  { id: 'market', name: 'Market', Icon: TrendingUp },
  { id: 'squads', name: 'Squads', Icon: Shield },
  { id: 'upload', name: 'Your data', Icon: Upload },
]

/** Accents fold, so "mbappe" finds Mbappé and "modric" finds Modrić. */
const fold = (s: string) => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase()

/**
 * The frame around every view: a rail that becomes a drawer under md, a player
 * search, and the press ticker at the foot of the rail.
 */
export default function Shell({ activeView, setActiveView, onSearchPick, children }: ShellProps) {
  const [open, setOpen] = useState(false)
  const [pi, setPi] = useState(0)
  const [hold, setHold] = useState(false)

  const [q, setQ] = useState('')
  const [players, setPlayers] = useState<any[]>([])
  const [loadState, setLoadState] = useState<'idle' | 'loading' | 'ready' | 'failed'>('idle')
  const [sopen, setSopen] = useState(false)
  const [cursor, setCursor] = useState(0)
  const input = useRef<HTMLInputElement>(null)

  const loadPlayers = async () => {
    if (loadState === 'loading' || loadState === 'ready') return
    setLoadState('loading')
    try { setPlayers((await api.players.getAll({ limit: 500 })) || []); setLoadState('ready') }
    catch (e) { console.error('Search load failed:', e); setLoadState('failed') }
  }
  const results = q.trim()
    ? players.filter((p) => fold(p.name ?? '').includes(fold(q.trim()))).slice(0, 7)
    : []
  const pick = (p: any) => { setQ(''); setSopen(false); input.current?.blur(); onSearchPick(p) }

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const typing = /^(INPUT|TEXTAREA|SELECT)$/.test((e.target as HTMLElement)?.tagName)
      if (e.key === '/' && !typing) { e.preventDefault(); input.current?.focus() }
      if (e.key === 'Escape') setOpen(false)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  useEffect(() => {
    if (hold || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
    const t = setInterval(() => setPi((p) => (p + 1) % PRESS.length), 6000)
    return () => clearInterval(t)
  }, [hold])

  const go = (id: string) => { setActiveView(id); setOpen(false) }

  const navList = (
    <nav className="flex flex-col gap-0.5" aria-label="Main">
      {NAV.map(({ id, name, Icon }) => {
        const on = activeView === id
        return (
          <button key={id} type="button" onClick={() => go(id)} aria-current={on ? 'page' : undefined}
            className={`flex min-h-[42px] items-center gap-3 rounded-lg px-3 text-left text-[15px] transition-colors ${
              on ? 'bg-desert-clay font-semibold text-desert-ink' : 'text-desert-muted hover:bg-desert-panel hover:text-desert-sand'}`}>
            <Icon className="h-[18px] w-[18px] shrink-0" aria-hidden />
            {name}
          </button>
        )
      })}
    </nav>
  )

  // The mark is the pitch seen from above: halfway line, centre circle, and
  // one player on it.
  const brand = (
    <div className="flex items-center gap-3 px-1">
      <svg viewBox="0 0 36 24" className="h-7 w-[42px] shrink-0" aria-hidden>
        <rect x="1" y="1" width="34" height="22" rx="2.5" fill="none" stroke="#F6EDDF" strokeWidth="1.8" />
        <path d="M18 1v22" stroke="#F6EDDF" strokeWidth="1.8" /><circle cx="18" cy="12" r="5" fill="#211810" stroke="#F6EDDF" strokeWidth="1.8" />
        <circle cx="27.5" cy="8.5" r="2.9" fill="#F08C4A" />
      </svg>
      <span className="font-display text-[1.625rem] font-bold leading-none" style={{ fontStretch: '125%', letterSpacing: '-0.03em' }}>Kümü</span>
    </div>
  )

  const item = PRESS[pi]
  const openPress = () => {
    go('dashboard')
    // The dashboard may still be mounting when the ticker is used elsewhere.
    setTimeout(() => window.dispatchEvent(new CustomEvent('kumu-open-press', { detail: item.id })), activeView === 'dashboard' ? 0 : 500)
  }
  const pressWidget = (
    <div className="border-t border-desert-hair pt-5" onMouseEnter={() => setHold(true)} onMouseLeave={() => setHold(false)}
      onFocus={() => setHold(true)} onBlur={() => setHold(false)}>
      <h2 className="m-0 px-1 text-sm">In the press</h2>
      <button type="button" onClick={openPress} className="group mt-1.5 block w-full rounded-lg px-1 py-1 text-left">
        <span key={pi} className="press-fade flex min-h-[132px] flex-col">
          <span className="line-clamp-4 text-[14.5px] leading-snug group-hover:text-desert-clay">{item.head}</span>
          <span className="mt-1.5 text-[13px] text-desert-faint">{item.source}, {shortDate(item.published)}</span>
          <span className="mt-1.5"><Terms terms={item.terms} /></span>
        </span>
      </button>
      <div className="mt-1 flex px-1">
        {PRESS.map((n, i) => (
          <button key={n.id} type="button" onClick={() => setPi(i)} aria-label={`Headline ${i + 1} of ${PRESS.length}`} aria-current={i === pi || undefined}
            className="flex h-6 flex-1 items-center pr-1">
            <span className={`h-[3px] w-full rounded ${i === pi ? 'bg-desert-clay' : 'bg-desert-hair'}`} />
          </button>
        ))}
      </div>
    </div>
  )

  return (
    <div className="min-h-screen md:grid md:grid-cols-[248px_minmax(0,1fr)]">
      <aside className="sticky top-0 hidden h-screen flex-col gap-7 overflow-y-auto bg-desert-surface px-4 py-5 md:flex">
        {brand}{navList}{pressWidget}
      </aside>

      <div className={`fixed inset-0 z-40 bg-black/70 transition-opacity md:hidden ${open ? 'opacity-100' : 'pointer-events-none opacity-0'}`} onClick={() => setOpen(false)} aria-hidden />
      <aside className={`fixed left-0 top-0 z-50 flex h-dvh w-[84vw] max-w-[320px] flex-col gap-7 overflow-y-auto bg-desert-surface px-4 py-5 transition-[transform,visibility] md:hidden ${open ? 'visible translate-x-0' : 'invisible -translate-x-full'}`}>
        <button type="button" onClick={() => setOpen(false)} aria-label="Close menu"
          className="absolute right-3 top-3 grid h-11 w-11 place-items-center rounded-md text-desert-muted">
          <X className="h-5 w-5" aria-hidden />
        </button>
        {brand}{navList}{pressWidget}
      </aside>

      <div className="flex min-w-0 flex-col">
        <header className="sticky top-0 z-30 flex items-center gap-3 border-b border-desert-hair bg-desert-bg px-4 py-2.5 sm:px-6 lg:px-10">
          <button type="button" onClick={() => setOpen(true)} aria-label="Open menu"
            className="-ml-2 grid h-11 w-11 shrink-0 place-items-center rounded-md text-desert-sand md:hidden">
            <Menu className="h-5 w-5" aria-hidden />
          </button>
          <div className="relative min-w-0 flex-1 md:max-w-[480px]">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-desert-faint" aria-hidden />
            <input ref={input} value={q} className="field !pl-9 md:!pr-10" placeholder="Search a player"
              role="combobox" aria-label="Search a player" aria-expanded={sopen && !!q.trim()} aria-controls="player-results" autoComplete="off"
              aria-activedescendant={results[cursor] ? `player-result-${results[cursor].id}` : undefined}
              onChange={(e) => { setQ(e.target.value); setCursor(0); setSopen(true) }}
              onFocus={() => { loadPlayers(); setSopen(true) }}
              onBlur={() => setSopen(false)}
              onKeyDown={(e) => {
                if (e.key === 'ArrowDown') { e.preventDefault(); setCursor((c) => Math.min(c + 1, results.length - 1)) }
                if (e.key === 'ArrowUp') { e.preventDefault(); setCursor((c) => Math.max(c - 1, 0)) }
                if (e.key === 'Enter' && results[cursor]) pick(results[cursor])
                if (e.key === 'Escape') { setQ(''); input.current?.blur() }
              }} />
            <kbd className="pointer-events-none absolute right-2.5 top-1/2 hidden -translate-y-1/2 rounded border border-desert-hair px-1.5 font-sans text-xs text-desert-faint md:block" aria-hidden>/</kbd>
            {sopen && q.trim() && (
              <div id="player-results" role="listbox" className="absolute inset-x-0 top-full z-40 mt-1.5 overflow-hidden rounded-lg bg-desert-panel py-1 shadow-2xl ring-1 ring-desert-edge">
                {results.length === 0 ? (
                  <div className="px-3 py-3 text-sm text-desert-muted">
                    {loadState === 'ready' ? `No player called “${q.trim()}”.`
                      : loadState === 'failed' ? 'The players did not load. Click the box to try again.' : 'Loading players…'}
                  </div>
                ) : results.map((p, i) => (
                  <button key={p.id} id={`player-result-${p.id}`} type="button" role="option" aria-selected={i === cursor} tabIndex={-1}
                    onMouseEnter={() => setCursor(i)} onMouseDown={(e) => { e.preventDefault(); pick(p) }}
                    className={`flex min-h-[42px] w-full items-center gap-3 px-3 text-left ${i === cursor ? 'bg-desert-hair' : ''}`}>
                    <span className="truncate">{p.name}</span>
                    <span className="ml-auto shrink-0 text-sm text-desert-muted">{p.position}, {p.currentTeam}</span>
                  </button>
                ))}
              </div>
            )}
          </div>
          <p className="m-0 ml-auto hidden whitespace-nowrap text-sm text-desert-muted lg:block">Reference data: StatsBomb, 2022 World Cup</p>
        </header>
        <main className="min-h-screen flex-1">{children}</main>
      </div>
    </div>
  )
}
