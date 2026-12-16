'use client'
import { useState, useEffect, type ReactNode } from 'react'
import { api } from '@/lib/api'
import { Home, Search, FileText, BarChart3, TrendingUp, Shield, Upload, Users, Menu, X } from 'lucide-react'

interface ShellProps {
  activeView: string
  setActiveView: (v: string) => void
  onSearchPick?: (player: any) => void
  children: ReactNode
}

const NAV = [
  { id: 'dashboard', name: 'Dashboard', Icon: Home },
  { id: 'matching', name: 'Player Matching', Icon: Search },
  { id: 'report', name: 'Scouting Report', Icon: FileText },
  { id: 'analytics', name: 'Analytics', Icon: BarChart3 },
  { id: 'market', name: 'Market', Icon: TrendingUp },
  { id: 'squads', name: 'Squads', Icon: Shield },
  { id: 'upload', name: 'Your Data', Icon: Upload },
]

// Seed headlines (real, from the web) with the fit term each one moves. This is
// the sidebar face of the press filter: a live feed would replace the seed, the
// fit read stays Kümü's. dir: down = a fit term falls, up = rises, watch = flagged.
const PRESS = [
  { src: 'ESPN', player: 'Bruno Fernandes', head: 'Masterclass piles pressure on United to keep him', term: 'Availability', dir: 'down' },
  { src: 'Flashscore', player: 'Kimmich', head: 'Extends Bayern deal to 2029', term: 'Availability', dir: 'down' },
  { src: 'Goal', player: 'Kimmich', head: 'Out of World Cup qualifier with ankle injury', term: 'Form', dir: 'down' },
  { src: 'ESPN', player: 'Bruno Fernandes', head: 'Galatasaray eye a move', term: 'Availability', dir: 'up' },
  { src: 'Goal', player: 'Messi', head: 'Contract “final details” being settled', term: 'Market anchor', dir: 'watch' },
  { src: 'Goal', player: 'Mbappé', head: 'Longevity to match the GOATs questioned', term: 'Growth', dir: 'watch' },
]

/**
 * The 2.0 shell: a dark "reflector" rail framing the content. The rail becomes a
 * hamburger drawer under md (mobile nav fix). The top bar carries a working
 * player search; the foot of the rail carries a press→fit ticker.
 */
export default function Shell({ activeView, setActiveView, onSearchPick, children }: ShellProps) {
  const [open, setOpen] = useState(false)
  const [pi, setPi] = useState(0)

  // --- top-bar search ---
  const [q, setQ] = useState('')
  const [players, setPlayers] = useState<any[]>([])
  const [loaded, setLoaded] = useState(false)
  const [sopen, setSopen] = useState(false)

  const loadPlayers = async () => {
    if (loaded) return
    setLoaded(true)
    try { const d = await api.players.getAll({ limit: 500 }); setPlayers(d || []) }
    catch (e) { console.error('Search load failed:', e) }
  }
  const results = q.trim()
    ? players.filter((p) => p.name?.toLowerCase().includes(q.trim().toLowerCase())).slice(0, 7)
    : []
  const pick = (p: any) => { setQ(''); setSopen(false); onSearchPick ? onSearchPick(p) : setActiveView('matching') }

  useEffect(() => {
    if (typeof window !== 'undefined' && window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
    const t = setInterval(() => setPi((p) => (p + 1) % PRESS.length), 4500)
    return () => clearInterval(t)
  }, [])

  const go = (id: string) => { setActiveView(id); setOpen(false) }

  const navList = (
    <nav className="flex flex-col gap-0.5">
      {NAV.map(({ id, name, Icon }) => {
        const on = activeView === id
        return (
          <button key={id} onClick={() => go(id)} aria-current={on ? 'page' : undefined}
            className={`relative flex items-center gap-3 rounded-lg px-2.5 py-2 text-left font-label text-[13px] tracking-wide transition-colors ${on ? 'text-desert-sand bg-white/5' : 'text-desert-muted hover:text-desert-sand hover:bg-white/[.03]'}`}>
            {on && <span className="absolute left-0 top-1.5 bottom-1.5 w-0.5 rounded bg-desert-clay" aria-hidden />}
            <Icon className="h-[17px] w-[17px] shrink-0" aria-hidden />
            {name}
          </button>
        )
      })}
    </nav>
  )

  const brand = (
    <div className="flex items-center gap-2.5 px-1.5">
      <span className="grid h-[30px] w-[30px] shrink-0 place-items-center rounded-md bg-desert-clay">
        <Users className="h-[17px] w-[17px] text-[#1a0f06]" aria-hidden />
      </span>
      <div>
        <div className="font-display text-xl leading-none tracking-tight text-desert-sand">Kümü</div>
        <div className="mt-0.5 font-label text-[10px] uppercase tracking-[0.14em] text-desert-muted">Scouting Intelligence</div>
      </div>
    </div>
  )

  const item = PRESS[pi]
  const dirColor = item.dir === 'down' ? 'border-[#e5655a]/35 text-[#e5655a]'
    : item.dir === 'up' ? 'border-[#2bbf4a]/35 text-[#2bbf4a]' : 'border-desert-hair text-desert-muted'
  const dirMark = item.dir === 'down' ? '▼' : item.dir === 'up' ? '▲' : '●'

  const pressWidget = (
    <div className="mt-2">
      <div className="rounded-lg border border-desert-hair bg-desert-sunk/50 p-3">
        <div className="mb-2 flex items-center gap-2 font-label text-[10px] uppercase tracking-[0.14em] text-desert-muted">
          <span className="h-1.5 w-1.5 rounded-full bg-[#2bbf4a]" aria-hidden /> In the press · fit
        </div>
        <button type="button" onClick={() => setActiveView('dashboard')} className="block w-full text-left">
          <div key={pi} className="press-fade">
            <div className="text-[11px] font-semibold text-desert-clay">{item.src} · {item.player}</div>
            <div className="mt-1 line-clamp-2 text-[12px] leading-snug text-desert-sand">{item.head}</div>
            <div className={`mt-2 inline-flex items-center gap-1 rounded-md border px-1.5 py-0.5 text-[10.5px] ${dirColor}`}>
              <span className="font-bold">{dirMark}</span> {item.term}
            </div>
          </div>
        </button>
        <div className="mt-2.5 flex gap-1" aria-hidden>
          {PRESS.map((_, i) => (
            <span key={i} className={`h-0.5 flex-1 rounded ${i === pi ? 'bg-desert-clay' : 'bg-desert-hair'}`} />
          ))}
        </div>
      </div>
    </div>
  )

  const searchBox = (
    <div className="relative min-w-0 flex-1">
      <div className="flex items-center gap-2 rounded-lg border border-desert-hair bg-desert-sunk px-3 py-2">
        <Search className="h-[15px] w-[15px] shrink-0 text-desert-muted" aria-hidden />
        <input
          value={q}
          onChange={(e) => { setQ(e.target.value); setSopen(true) }}
          onFocus={() => { loadPlayers(); setSopen(true) }}
          onBlur={() => setTimeout(() => setSopen(false), 150)}
          onKeyDown={(e) => { if (e.key === 'Enter' && results[0]) pick(results[0]) }}
          placeholder="Search players, clubs, reports…"
          className="w-full border-0 bg-transparent p-0 text-[13px] text-desert-sand outline-none placeholder:text-desert-muted focus:ring-0"
          aria-label="Search players"
        />
      </div>
      {sopen && q.trim() && (
        <div className="absolute left-0 right-0 top-full z-40 mt-1 overflow-hidden rounded-lg border border-desert-hair bg-desert-surface shadow-2xl">
          {results.length === 0 ? (
            <div className="px-3 py-3 text-[12px] text-desert-muted">{loaded ? 'No players match.' : 'Loading players…'}</div>
          ) : results.map((p) => (
            <button key={p.id} type="button" onMouseDown={(e) => { e.preventDefault(); pick(p) }}
              className="flex w-full items-center gap-2 px-3 py-2 text-left hover:bg-desert-sunk">
              <span className="truncate text-[13px] text-desert-sand">{p.name}</span>
              <span className="ml-auto shrink-0 text-[11px] text-desert-muted">{p.position}{p.currentTeam ? ` · ${p.currentTeam}` : ''}</span>
            </button>
          ))}
        </div>
      )}
    </div>
  )

  return (
    <div className="min-h-screen md:grid md:grid-cols-[244px_1fr]">
      <aside className="sticky top-0 hidden h-screen flex-col gap-6 border-r border-desert-hair bg-desert-surface p-4 md:flex">
        {brand}
        {navList}
        {pressWidget}
      </aside>

      <div className={`fixed inset-0 z-40 bg-black/60 transition-opacity md:hidden ${open ? 'opacity-100' : 'pointer-events-none opacity-0'}`} onClick={() => setOpen(false)} aria-hidden />
      <aside className={`fixed left-0 top-0 z-50 flex h-screen w-[82vw] max-w-[300px] flex-col gap-6 border-r border-desert-hair bg-desert-surface p-4 transition-transform md:hidden ${open ? 'translate-x-0' : '-translate-x-full'}`}>
        <button onClick={() => setOpen(false)} aria-label="Close menu"
          className="absolute right-3 top-3.5 grid h-8 w-8 place-items-center rounded-md border border-desert-hair text-desert-muted">
          <X className="h-4 w-4" />
        </button>
        {brand}
        {navList}
        {pressWidget}
      </aside>

      <div className="flex min-w-0 flex-col">
        <header className="sticky top-0 z-30 flex items-center gap-3 border-b border-desert-hair bg-desert-bg/90 px-4 py-2.5 backdrop-blur md:px-5">
          <button onClick={() => setOpen(true)} aria-label="Open menu"
            className="grid h-9 w-9 place-items-center rounded-lg border border-desert-hair text-desert-sand md:hidden">
            <Menu className="h-[18px] w-[18px]" />
          </button>
          {searchBox}
          <div className="hidden items-center gap-2 whitespace-nowrap text-[12px] text-desert-muted sm:flex">
            <span className="h-[7px] w-[7px] rounded-full bg-[#2bbf4a]" aria-hidden /> Data: StatsBomb · verified
          </div>
          <div className="hidden items-center gap-2 whitespace-nowrap rounded-lg border border-desert-hair px-2.5 py-1.5 text-[12.5px] text-desert-sand lg:flex">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} className="h-3.5 w-3.5 text-desert-muted"><rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/></svg>
            Season 2025–26
          </div>
          <div className="grid h-9 w-9 shrink-0 place-items-center rounded-lg border border-desert-hair bg-desert-panel text-[12px] font-semibold text-desert-muted">AR</div>
        </header>
        <main className="min-h-screen flex-1 bg-desert-bg text-desert-sand">{children}</main>
      </div>
    </div>
  )
}
