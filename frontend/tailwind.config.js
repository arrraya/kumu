/** @type {import('tailwindcss').Config} */
module.exports = {
  content: [
    './app/**/*.{js,ts,jsx,tsx,mdx}',
    './components/**/*.{js,ts,jsx,tsx,mdx}',
    './lib/**/*.{js,ts,jsx,tsx,mdx}',
  ],
  theme: {
    extend: {
      colors: {
        // DESERT. Four grounds, each one visibly above the last, so a surface
        // is told apart by its own tone and not only by the line around it.
        // Every text colour here clears 4.5:1 on every ground, `faint`
        // included: the previous faint read at 3.3:1 and carried real words.
        desert: {
          sunk: '#110C07', bg: '#17110B', surface: '#211810', panel: '#2D2217',
          hair: '#3A2D20', edge: '#7A654E',
          sand: '#F6EDDF', muted: '#C9B79F', faint: '#A08D75',
          clay: '#F08C4A', claydeep: '#D9743A', ink: '#1E1006',
        },
        // THE TWO DATA SERIES: claydeep is A, oasis is B. Oasis also marks
        // comparable players on the pitch. Nothing decorative may use it.
        oasis: '#5E9BD8',
        // Direction, where a sign is read before its figure. Always beside a
        // sign or an arrow, never colour alone.
        gain: '#57C878',
        loss: { DEFAULT: '#F2806F', wash: '#3A1D17' },
        // PROVENANCE, and nothing else: a reader must never have to ask
        // whether an underline means "estimated" or "player A".
        flag: { DEFAULT: '#E6B65C', mark: '#E6B65C', wash: '#33270F' },
        // The ground under a spatial figure, and its lines.
        pitch: { DEFAULT: '#2A2114', band: '#2F2517', line: '#6E5F45' },
      },
      fontFamily: {
        // One family. Archivo is a variable face with a width axis, so the
        // roles are told apart by width and weight: wide for names and
        // figures, normal for reading, narrow where a table needs room. The
        // widths are set in globals.css, next to the @font-face.
        display: ['Archivo', 'system-ui', 'sans-serif'],
        sans: ['Archivo', 'system-ui', 'sans-serif'],
        label: ['Archivo', 'system-ui', 'sans-serif'],
      },
      fontSize: {
        'data-xl': ['4.5rem', { lineHeight: '0.95', letterSpacing: '-0.03em' }],
        'data-lg': ['3.25rem', { lineHeight: '0.95', letterSpacing: '-0.03em' }],
        'data-md': ['2rem', { lineHeight: '1', letterSpacing: '-0.02em' }],
        label: ['0.8125rem', { lineHeight: '1.35', letterSpacing: '0' }],
      },
      gridTemplateColumns: {
        // The pitch Kumü already computes: six columns by four bands. See
        // .grid-doc in globals.css for screens with no geography.
        zones: 'repeat(6, minmax(0, 1fr))',
        doc: 'repeat(12, minmax(0, 1fr))',
      },
      maxWidth: { read: '68ch', page: '1440px' },
    },
  },
  plugins: [],
}
