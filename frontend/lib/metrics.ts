/**
 * The eight measured metrics, and what Kumü computes from them in the browser.
 *
 * The list and the percentile lived inside Analytics. The dashboard needs both,
 * and a percentile defined twice is how two tabs end up disagreeing about the
 * same player, so they live here and both screens import them.
 */

export type Metric = {
  path: [string, string]
  label: string
  fmt: (v: number) => string
}

const two = (v: number) => v.toFixed(2)

export const METRICS: Metric[] = [
  { path: ['passing', 'completion_rate'], label: 'Pass completion', fmt: (v) => `${(v * 100).toFixed(1)}%` },
  { path: ['passing', 'key_passes_per_90'], label: 'Key passes', fmt: two },
  { path: ['passing', 'progressive_passes_per_90'], label: 'Progressive passes', fmt: two },
  { path: ['shooting', 'goals_per_90'], label: 'Goals', fmt: two },
  { path: ['shooting', 'assists_per_90'], label: 'Assists', fmt: two },
  { path: ['shooting', 'shots_per_90'], label: 'Shots', fmt: two },
  { path: ['defensive', 'tackles_per_90'], label: 'Tackles', fmt: two },
  { path: ['defensive', 'interceptions_per_90'], label: 'Interceptions', fmt: two },
]

export const getMetric = (player: any, path: readonly string[]): number | null => {
  const v = path.reduce((acc: any, k) => (acc ? acc[k] : undefined), player?.metrics)
  return typeof v === 'number' ? v : null
}

/**
 * Percentile of a player's metric among peers in the same position.
 *
 * `players` is the reference population. A client's own player is ranked
 * against it without being part of it, so he is never counted as his own peer.
 *
 * `below / n` is the conservative reading of a tie: the floor of the band the
 * value sits in, which is what the backend settled on. The one case it gets
 * wrong is a tie that reaches the bottom, where `below` is nought not because
 * the player is under everyone but because nobody is under a floor they all
 * share. Most central midfielders score no goals in four matches; a midfielder
 * who scored none is level with them, and a rank of 0 says he is beneath them.
 *
 * Alone at the bottom is still a rank, and still nought: one player under
 * everyone is a fact about him.
 */
export const percentileAmong = (
  players: any[], player: any, path: readonly string[],
): number | null => {
  const value = getMetric(player, path)
  if (value === null) return null
  const ranked = players.filter((p) => p.position === player.position && getMetric(p, path) !== null)
  const peers = ranked.map((p) => getMetric(p, path) as number)
  if (peers.length < 5) return null
  const below = peers.filter((v) => v < value).length
  const level = ranked.filter((p) => p.id !== player.id && getMetric(p, path) === value).length
  if (below === 0 && level > 0) return null
  return Math.round((below / peers.length) * 100)
}

/**
 * The players whose measured output is closest to this one's.
 *
 * Each metric is put on a common scale (standard deviations across the loaded
 * population), and the gap between two players is the root mean square of
 * their eight differences. So a gap of 0 is the same output and a gap of 1 is
 * one standard deviation apart on a typical metric. No weighting, and no
 * percentage: "87% similar" would need a hundred that means something.
 *
 * Position is not used. A full back whose output matches a wing back on the
 * other side is a real answer, and filtering by position would hide it.
 */
export type Comparable = { player: any; gap: number }

export const buildComparables = (players: any[]) => {
  const rows = players
    .map((p) => ({ p, v: METRICS.map((m) => getMetric(p, m.path)) }))
    .filter((r): r is { p: any; v: number[] } => r.v.every((x) => x !== null))
  const n = rows.length
  const scale = METRICS.map((_, k) => {
    const mean = rows.reduce((s, r) => s + r.v[k], 0) / Math.max(1, n)
    const sd = Math.sqrt(rows.reduce((s, r) => s + (r.v[k] - mean) ** 2, 0) / Math.max(1, n))
    return sd || 1
  })
  const byId = new Map(rows.map((r) => [r.p.id, r]))
  return (player: any, count = 5): Comparable[] => {
    const me = byId.get(player?.id)
    if (!me) return []
    return rows
      .filter((r) => r.p.id !== player.id)
      .map((r) => ({
        player: r.p,
        gap: Math.sqrt(
          r.v.reduce((s, x, k) => s + ((x - me.v[k]) / scale[k]) ** 2, 0) / METRICS.length),
      }))
      .sort((a, b) => a.gap - b.gap)
      .slice(0, count)
  }
}
