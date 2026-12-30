/**
 * Where every player in the population goes on the pitch.
 *
 * A dot sits at the average position of that player's touches, read from the
 * same 6 x 4 zone matrix the pitch maps draw. Nothing is assigned by position
 * label: left backs end up on the left because that is where they touch the
 * ball. StatsBomb orientation: x runs 0-120 towards the opponent's goal, y
 * runs 0-80 from the attacking left.
 */

export const PITCH = { w: 120, h: 80 }

export type Node = {
  id: string
  player: any
  x: number
  y: number
  r: number
  index: number | null
  /** Goalkeepers: the source carries no touch zones, so they wait in their box. */
  parked: boolean
}

const touchCentre = (player: any): [number, number] | null => {
  const zones: Record<string, number> = player?.spatial_profile?.touch_zones ?? {}
  const grid = player?.spatial_profile?.grid ?? { cols: 6, rows: 4 }
  let n = 0, sx = 0, sy = 0
  for (const [z, count] of Object.entries(zones)) {
    const i = Number(z)
    n += count
    sx += count * ((i % grid.cols) + 0.5) * (PITCH.w / grid.cols)
    sy += count * (Math.floor(i / grid.cols) + 0.5) * (PITCH.h / grid.rows)
  }
  return n ? [sx / n, sy / n] : null
}

const radius = (index: number | null) =>
  index === null ? 0.6 : 0.6 + Math.pow(Math.max(0, Math.min(1, (index - 45) / 55)), 1.7) * 1.15

export const layoutPopulation = (players: any[]): Node[] => {
  const placed: (Node & { ax: number; ay: number })[] = []
  const parked: Node[] = []
  players.forEach((player) => {
    const index = player.performanceIndex?.value ?? null
    const c = touchCentre(player)
    const base = { id: String(player.id), player, r: radius(index), index }
    if (c) placed.push({ ...base, x: c[0], y: c[1], ax: c[0], ay: c[1], parked: false })
    else parked.push({ ...base, x: 0, y: 0, parked: true })
  })

  // Overlapping dots are nudged just far enough apart to be told from each
  // other, and pulled back towards their true position on every pass.
  for (let pass = 0; pass < 90; pass++) {
    for (let i = 0; i < placed.length; i++) {
      for (let j = i + 1; j < placed.length; j++) {
        const a = placed[i], b = placed[j]
        const need = a.r + b.r + 0.35
        const dx = b.x - a.x, dy = b.y - a.y
        if (Math.abs(dx) > need || Math.abs(dy) > need) continue
        const d = Math.hypot(dx, dy) || 0.01
        if (d >= need) continue
        const push = (need - d) / 2
        const ux = d < 0.02 ? Math.cos(i * 2.4) : dx / d
        const uy = d < 0.02 ? Math.sin(i * 2.4) : dy / d
        a.x -= ux * push; a.y -= uy * push
        b.x += ux * push; b.y += uy * push
      }
    }
    if (pass < 80) placed.forEach((p) => { p.x += (p.ax - p.x) * 0.04; p.y += (p.ay - p.y) * 0.04 })
  }

  // Their own penalty area, best first, in rows across the goal.
  parked.sort((a, b) => (b.index ?? 0) - (a.index ?? 0))
  const rows = 8
  parked.forEach((p, i) => {
    p.x = 3 + Math.floor(i / rows) * 3.6
    p.y = PITCH.h / 2 + ((i % rows) - (rows - 1) / 2) * 4.4
  })
  return [...placed, ...parked]
}
