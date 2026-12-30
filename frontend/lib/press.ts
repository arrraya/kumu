/**
 * Press file: headlines read and dated by hand, not a feed.
 *
 * `published` and `link` are the article's own. `effect` and `terms` are an
 * editor's note on which part of a fit the story would touch. Nothing here
 * changes an index or a fit, and the interface says so. Checked 30 Dec 2026.
 */
export type Direction = 'up' | 'down' | 'watch'

export type PressItem = {
  id: number
  player: string
  source: string
  published: string
  link: string
  head: string
  summary: string
  effect: string
  terms: [string, Direction][]
}

export const PRESS_CHECKED = '2026-12-30'

export const PRESS: PressItem[] = [
  { id: 1, player: 'Bruno Fernandes', source: 'Sports Mole', published: '2026-12-28',
    link: 'https://www.sportsmole.co.uk/football/man-utd/news/better-than-henry-fernandes-closes-in-on-pl-history_611932.html',
    head: 'How Bruno Fernandes matched Thierry Henry while quietly chasing a record few remember',
    summary: 'An assist in the 2–0 win over Nottingham Forest was his 19th in the league in 2026.',
    effect: 'Creating at this rate makes him dearer to buy and gives United less reason to sell.',
    terms: [['Form', 'up'], ['Price', 'up']] },
  { id: 2, player: 'Kylian Mbappé', source: 'Tribuna', published: '2026-12-27',
    link: 'https://tribuna.com/en/news/2026-12-27-real-madrid-set-timeline-for-mbappe-contract-talks-after-bellingham-renewal-plans/',
    head: 'Real Madrid set timeline for Mbappe contract talks',
    summary: 'Talks would wait until the summer. His current deal runs to June 2029.',
    effect: 'Two and a half years of contract keep the selling club in control of any price.',
    terms: [['Availability', 'down'], ['Contract', 'watch']] },
  { id: 3, player: 'Kylian Mbappé', source: 'Real Madrid', published: '2026-12-20',
    link: 'https://www.realmadrid.com/en-US/news/football/first-team/reports/cronica-deportivo-rm-j17-liga-20-12-2026',
    head: 'Madrid ends the year with a victory and a brace from Mbappé',
    summary: 'He scored twice at Deportivo, the first from the penalty spot, in the last match of 2026.',
    effect: 'Current output, reported by his own club. It supports the price and says nothing about a sale.',
    terms: [['Form', 'up']] },
  { id: 4, player: 'Bruno Fernandes', source: 'Tribuna', published: '2026-12-17',
    link: 'https://tribuna.com/en/news/2026-12-17-manchester-united-expected-to-reject-any-january-offers-for-bruno-fernandes/',
    head: 'Manchester United expected to reject any January offers for Bruno Fernandes',
    summary: 'Journalist Ben Jacobs expects United to turn down even a very large bid mid-season.',
    effect: 'Not a January target. Summer 2027 is the earliest realistic window to plan for.',
    terms: [['Availability', 'down']] },
  { id: 5, player: 'Lionel Messi', source: 'Reuters, via TimesLIVE', published: '2026-12-08',
    link: 'https://www.timeslive.co.za/sport/soccer/2026-12-08-lionel-messi-confirms-he-will-play-for-inter-miami-in-2027/',
    head: 'Lionel Messi confirms he will play for Inter Miami in 2027',
    summary: 'He told ESPN he is staying for the 2027 sprint season, ending talk of a return to Argentina.',
    effect: 'Off the market for 2027. Keep him as a benchmark for strikers rather than a target.',
    terms: [['Availability', 'down']] },
  { id: 6, player: 'Joshua Kimmich', source: 'Bavarian Football Works', published: '2026-12-02',
    link: 'https://www.bavarianfootballworks.com/bayern-munich-bundesliga/288685/breaking-dfb-announces-three-game-suspension-for-bayern-munichs-joshua-kimmich',
    head: 'DFB announces three-game suspension for Bayern Munich’s Joshua Kimmich',
    summary: 'A red card against Hamburg cost him three league matches. Bayern’s appeal was later rejected.',
    effect: 'A short absence. It interrupts his run of matches without changing what he is worth.',
    terms: [['Minutes', 'down'], ['Discipline', 'watch']] },
]

export const shortDate = (iso: string) =>
  new Date(`${iso}T12:00:00`).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })

export const DIRECTION: Record<Direction, { mark: string; word: string; cls: string }> = {
  up: { mark: '▲', word: 'up', cls: 'text-gain' },
  down: { mark: '▼', word: 'down', cls: 'text-loss' },
  watch: { mark: '●', word: 'watch', cls: 'text-desert-faint' },
}
