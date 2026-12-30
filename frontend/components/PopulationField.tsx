'use client'
import React, { useEffect, useMemo, useRef, useState } from 'react'
import { PITCH, type Node } from '@/lib/population'
import type { Comparable } from '@/lib/metrics'

/**
 * The whole population on one pitch.
 *
 * Each dot is a player, standing where he touches the ball on average. The
 * selected player lights up the zones he works in and is joined to the five
 * players whose measured output is closest to his.
 *
 * The pitch turns upright on a narrow screen, attacking up the page, because
 * 120 units across a phone would leave the dots too small to touch.
 */

type Props = {
  nodes: Node[]
  selectedId: string | null
  comparables: Comparable[]
  isActive: (n: Node) => boolean
  onSelect: (player: any) => void
  /** Told when the pitch turns, so the caption can name the direction of play. */
  onTurn?: (upright: boolean) => void
}

// One hue, dark to light. Brightness repeats what size already says, so the
// strongest players are found without reading a number.
const tone = (index: number | null) =>
  index === null ? 'none'
    : index >= 90 ? '#F6EDDF' : index >= 80 ? '#D3BD9C' : index >= 70 ? '#A98F6D' : '#7C674C'

const surname = (name: string) => {
  const parts = name.split(' ')
  return parts.length < 2 ? name : parts.slice(1).join(' ')
}

const PopulationField: React.FC<Props> = ({ nodes, selectedId, comparables, isActive, onSelect, onTurn }) => {
  const box = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(0)
  const [hoverId, setHoverId] = useState<string | null>(null)

  useEffect(() => {
    const el = box.current
    if (!el) return
    const ro = new ResizeObserver(([e]) => setWidth(e.contentRect.width))
    ro.observe(el)
    return () => ro.disconnect()
  }, [])

  const upright = width > 0 && width < 560
  useEffect(() => { onTurn?.(upright) }, [upright, onTurn])
  const vw = upright ? PITCH.h : PITCH.w
  const vh = upright ? PITCH.w : PITCH.h
  const k = width / vw
  const at = (x: number, y: number): [number, number] => (upright ? [y, PITCH.w - x] : [x, y])
  const rect = (x: number, y: number, w: number, h: number) => {
    const [ax, ay] = at(x, y), [bx, by] = at(x + w, y + h)
    return { x: Math.min(ax, bx), y: Math.min(ay, by), width: Math.abs(bx - ax), height: Math.abs(by - ay) }
  }
  const dot = upright ? 1.25 : 1

  const byId = useMemo(() => new Map(nodes.map((n) => [n.id, n])), [nodes])
  const selected = selectedId ? byId.get(selectedId) ?? null : null
  const linked = useMemo(
    () => comparables.map((c) => byId.get(String(c.player.id))).filter((n): n is Node => !!n),
    [comparables, byId])
  const linkedIds = useMemo(() => new Set(linked.map((n) => n.id)), [linked])
  const crowd = useMemo(() => nodes.filter((n) => n.id !== selectedId && !linkedIds.has(n.id)), [nodes, selectedId, linkedIds])
  const hover = hoverId ? byId.get(hoverId) ?? null : null

  const zones = useMemo(() => {
    const t: Record<string, number> = selected?.player?.spatial_profile?.touch_zones ?? {}
    const max = Math.max(1, ...Object.values(t))
    return Object.entries(t).map(([z, n]) => ({ z: Number(z), w: Math.pow(n / max, 1.6) }))
  }, [selected])

  const nearest = (e: React.PointerEvent | React.MouseEvent): Node | null => {
    const r = box.current!.getBoundingClientRect()
    const px = (e.clientX - r.left) / k, py = (e.clientY - r.top) / k
    let best: Node | null = null, bd = 22 / k
    for (const n of nodes) {
      if (!isActive(n) && n.id !== selectedId && !linkedIds.has(n.id)) continue
      const [x, y] = at(n.x, n.y)
      const d = Math.hypot(x - px, y - py) - n.r * dot
      if (d < bd) { bd = d; best = n }
    }
    return best
  }

  // Arrow keys walk to the nearest player in that direction.
  const onKey = (e: React.KeyboardEvent) => {
    const dir = ({ ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] } as Record<string, number[]>)[e.key]
    if (!dir) return
    e.preventDefault()
    const from = selected ?? nodes[0]
    const [fx, fy] = at(from.x, from.y)
    let best: Node | null = null, bs = Infinity
    for (const n of nodes) {
      if (n.id === from.id || !isActive(n)) continue
      const [x, y] = at(n.x, n.y)
      const along = (x - fx) * dir[0] + (y - fy) * dir[1]
      const across = Math.abs((x - fx) * dir[1]) + Math.abs((y - fy) * dir[0])
      if (along <= 0.2) continue
      const s = along + across * 2.5
      if (s < bs) { bs = s; best = n }
    }
    if (best) onSelect(best.player)
  }

  // Names go beside their dot, on whichever side is free of the names already
  // placed. The selected player chooses first.
  const labels = useMemo(() => {
    if (!width || !selected) return []
    const taken: { x: number; y: number; w: number; h: number }[] =
      [selected, ...linked].map((n) => {
        const [x, y] = at(n.x, n.y), r = n.r * dot * k + 2
        return { x: x * k - r, y: y * k - r, w: r * 2, h: r * 2 }
      })
    return [selected, ...linked].map((n, i) => {
      const main = i === 0
      const text = main ? n.player.name : surname(n.player.name)
      const w = text.length * (main ? 8.6 : 7) + 12, h = main ? 25 : 21
      const [cx, cy] = at(n.x, n.y), x = cx * k, y = cy * k, r = n.r * dot * k + 6
      const spots = [
        [x + r, y - h / 2], [x - r - w, y - h / 2], [x - w / 2, y - r - h], [x - w / 2, y + r],
        [x + r, y - h - 6], [x + r, y + 6], [x - r - w, y - h - 6], [x - r - w, y + 6],
        [x + r, y + 24], [x - r - w, y + 24], [x + r, y - h - 24], [x - r - w, y - h - 24],
      ]
      const cost = ([sx, sy]: number[]) => {
        let c = 0
        if (sx < 4 || sx + w > width - 4 || sy < 4 || sy + h > vh * k - 4) c += 1e5
        for (const t of taken) {
          const ox = Math.min(sx + w, t.x + t.w) - Math.max(sx, t.x)
          const oy = Math.min(sy + h, t.y + t.h) - Math.max(sy, t.y)
          if (ox > 0 && oy > 0) c += ox * oy
        }
        return c
      }
      const spot = spots.reduce((a, b) => (cost(b) < cost(a) ? b : a))
      taken.push({ x: spot[0], y: spot[1], w, h })
      return { id: n.id, text, main, left: spot[0], top: spot[1] }
    })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [width, selected, linked, upright])

  const tip = hover && hover.id !== selectedId ? at(hover.x, hover.y) : null

  return (
    <div ref={box} className="relative w-full select-none" style={{ aspectRatio: `${vw} / ${vh}` }}>
      <svg
        viewBox={`0 0 ${vw} ${vh}`}
        className="absolute inset-0 h-full w-full cursor-pointer rounded-xl"
        role="application"
        tabIndex={0}
        aria-label={`${nodes.length} players on a pitch, each placed at their average touch position. Use the arrow keys to move between players; the table below lists the same players.`}
        onPointerMove={(e) => { if (e.pointerType === 'mouse') setHoverId(nearest(e)?.id ?? null) }}
        onPointerLeave={() => setHoverId(null)}
        onClick={(e) => { const n = nearest(e); if (n) onSelect(n.player) }}
        onKeyDown={onKey}
      >
        <rect width={vw} height={vh} fill="#2A2114" />
        {[1, 3, 5].map((c) => <rect key={c} {...rect(c * 20, 0, 20, PITCH.h)} fill="#2F2517" />)}

        <g>
          {zones.map(({ z, w }) => (
            <rect key={z} {...rect((z % 6) * 20, Math.floor(z / 6) * 20, 20, 20)}
              fill="#F08C4A" fillOpacity={w * 0.3} style={{ transition: 'fill-opacity .45s' }} />
          ))}
        </g>

        <g fill="none" stroke="#6E5F45" strokeWidth={0.22}>
          <rect x={0.4} y={0.4} width={vw - 0.8} height={vh - 0.8} />
          <line x1={at(60, 0)[0]} y1={at(60, 0)[1]} x2={at(60, 80)[0]} y2={at(60, 80)[1]} />
          <circle cx={at(60, 40)[0]} cy={at(60, 40)[1]} r={9.15} />
          <rect {...rect(0.4, 20, 16.1, 40)} /><rect {...rect(103.5, 20, 16.1, 40)} />
          <rect {...rect(0.4, 31, 5.1, 18)} /><rect {...rect(114.5, 31, 5.1, 18)} />
        </g>

        <g>
          {crowd.map((n) => {
            const [cx, cy] = at(n.x, n.y)
            return (
              <circle key={n.id} cx={cx} cy={cy} r={n.r * dot} fill={tone(n.index)}
                stroke={n.index === null ? '#A08D75' : 'none'} strokeWidth={0.2}
                style={{ opacity: isActive(n) ? 0.72 : 0.12, transition: 'opacity .3s' }} />
            )
          })}
        {selected && linked.map((n, i) => {
          const [x1, y1] = at(selected.x, selected.y), [x2, y2] = at(n.x, n.y)
          return <line key={`${selected.id}-${n.id}`} x1={x1} y1={y1} x2={x2} y2={y2}
            stroke="#5E9BD8" strokeWidth={0.42} pathLength={1} className="field-link"
            style={{ animationDelay: `${i * 60}ms` }} />
        })}

          {[...linked, ...(selected ? [selected] : [])].map((n) => {
            const [cx, cy] = at(n.x, n.y), isSel = n.id === selectedId
            return (
              <circle key={n.id} cx={cx} cy={cy} r={Math.max(n.r, isSel ? 1.6 : 1.1) * dot}
                fill={isSel ? '#F08C4A' : '#5E9BD8'} stroke="#17110B" strokeWidth={0.4} />
            )
          })}
          {hover && hover.id !== selectedId && (
            <circle cx={at(hover.x, hover.y)[0]} cy={at(hover.x, hover.y)[1]} r={hover.r * dot + 0.6}
              fill="none" stroke="#F6EDDF" strokeWidth={0.3} />
          )}
        </g>
      </svg>

      {labels.map((l) => (
        <span key={l.id} aria-hidden
          className={`pointer-events-none absolute whitespace-nowrap rounded px-1.5 leading-tight ${
            l.main ? 'bg-desert-clay py-1 text-[13px] font-semibold text-desert-ink'
              : 'bg-desert-bg/85 py-0.5 text-[12.5px] text-desert-sand'}`}
          style={{ left: l.left, top: l.top }}>
          {l.text}
        </span>
      ))}

      {tip && hover && (
        <div className="pointer-events-none absolute z-10 whitespace-nowrap rounded-md bg-desert-sand px-2.5 py-1.5 text-[13px] leading-snug text-desert-ink shadow-xl"
          style={{
            left: Math.min(Math.max(tip[0] * k, 90), width - 90), top: tip[1] * k - 12,
            transform: tip[1] * k < 70 ? 'translate(-50%, 28px)' : 'translate(-50%, -100%)',
          }}>
          <div className="font-semibold">{hover.player.name}</div>
          <div>{hover.player.position}, {hover.player.currentTeam}. {hover.index === null ? 'No index' : `Index ${hover.index.toFixed(1)}`}</div>
        </div>
      )}
    </div>
  )
}

export default PopulationField
