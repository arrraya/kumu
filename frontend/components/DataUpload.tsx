'use client'
import React, { useCallback, useMemo, useState } from 'react'
import { AlertTriangle, CheckCircle2, LogIn, LogOut, Upload, XCircle } from 'lucide-react'
import { apiService, session } from '@/lib/api'

/**
 * Loading a club's own data.
 *
 * The order here is deliberate: a payload can be VALIDATED without an account,
 * because deciding whether your data is usable should not require signing up
 * first. Only writing needs a login. The capability report is shown before the
 * upload button appears, so nobody discovers a section is empty after the fact
 * — the same declared-provenance habit the reports follow, moved to the moment
 * the data changes hands.
 */

const CAPABILITY_LABELS: Record<string, string> = {
  comparison: 'Player comparison',
  form_and_market: 'Form and market pricing',
  squad_fit: 'Fit against your squad',
  style_fit: 'Style fit',
  physical_profile: 'Physical profile',
  observed_valuation: 'Observed valuation',
}

const EJEMPLO = {
  source: 'my-provider',
  club: {
    external_id: 'my-club',
    name: 'Your club',
    league: 'League',
    budget: 8000000,
    possession: 0.53,
    pressing_intensity: 0.6,
    squad: ['player-1'],
  },
  players: [
    {
      external_id: 'player-1',
      name: 'Player name',
      position: 'ST',
      metrics: { shooting: { goals_per_90: 0.5, shots_per_90: 2.4 } },
      performance_history: [
        { match_id: 1, goals: 1, shots: 3, pass_completion: 0.78 },
        { match_id: 2, goals: 0, shots: 2, pass_completion: 0.81 },
        { match_id: 3, goals: 1, shots: 4, pass_completion: 0.75 },
      ],
    },
  ],
}

const DataUpload: React.FC = () => {
  const [raw, setRaw] = useState('')
  const [report, setReport] = useState<any>(null)
  // The exact text the report and the result describe. A boolean "it was
  // checked" could outlive the thing it was checked against: validate file
  // A, load file B, and Save stayed enabled while the panel still listed
  // what A unlocked - so the file that reached Kumu was never the file the
  // screen reported on. Binding the verdict to its subject makes that
  // state impossible to express rather than something to remember to clear.
  const [sello, setSello] = useState<string | null>(null)
  const [result, setResult] = useState<any>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [signedIn, setSignedIn] = useState(() => Boolean(session.get()))
  const [org, setOrg] = useState<string | null>(null)
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')

  // The token may be discarded after mount if the backend no longer accepts
  // it; reflect that instead of showing a sign-out button for a dead session.
  React.useEffect(() => {
    const onExpired = () => { setSignedIn(false); setOrg(null) }
    window.addEventListener('kumu-session-expired', onExpired)
    return () => window.removeEventListener('kumu-session-expired', onExpired)
  }, [])

  const parsed = useMemo(() => {
    if (!raw.trim()) return null
    try {
      return JSON.parse(raw)
    } catch {
      return undefined // distinct from null: present but unparseable
    }
  }, [raw])

  // Whether what is on screen still describes what is in the box.
  const vigente = sello !== null && sello === raw

  const login = useCallback(async () => {
    setError(null)
    setBusy(true)
    try {
      const data = await apiService.auth.login(email, password)
      setOrg(data.organization)
      setSignedIn(true)
      setPassword('')
    } catch {
      setError('We could not sign you in with those details.')
    } finally {
      setBusy(false)
    }
  }, [email, password])

  const logout = useCallback(() => {
    apiService.auth.logout()
    setSignedIn(false)
    setOrg(null)
    setResult(null)
  }, [])

  const validate = useCallback(async () => {
    setError(null)
    setResult(null)
    setBusy(true)
    try {
      setReport(await apiService.ingest.validate(parsed))
      setSello(raw)
    } catch (e: any) {
      setReport(null)
      setSello(null)
      const detail = e?.response?.data?.detail
      setError(
        Array.isArray(detail)
          ? detail.map((d: any) => `${d.loc?.join('.')}: ${d.msg}`).join(' · ')
          : 'The file does not meet the data contract.'
      )
    } finally {
      setBusy(false)
    }
  }, [parsed, raw])

  const upload = useCallback(async () => {
    setError(null)
    setBusy(true)
    try {
      setResult(await apiService.ingest.upload(parsed))
    } catch (e: any) {
      setError(e?.response?.status === 401
        ? 'Your session expired. Sign in again.'
        : 'We could not load the data.')
      if (e?.response?.status === 401) setSignedIn(false)
    } finally {
      setBusy(false)
    }
  }, [parsed])

  const readFile = useCallback((file: File) => {
    const reader = new FileReader()
    reader.onload = () => setRaw(String(reader.result || ''))
    reader.readAsText(file)
  }, [])

  return (
    /* .grid-doc, the twelve document columns: this screen has no position on
       a pitch. Every card below spans all twelve, which is what it was
       already doing through space-y - the difference is that it now says so,
       and the sign-in row beneath can declare fractions of the same measure
       instead of inventing its own. */
    <div className="page grid-doc !max-w-5xl content-start">
      <div className="col-span-12 pb-2">
        <div className="flex items-start justify-between gap-4">
          <div>
            <h1 className="page-title">Your data</h1>
            <p className="page-lede">
              Kumü measures your players against the reference population, so a small
              squad still gets indices comparable to any other club's.
            </p>
          </div>
          {signedIn ? (
            <button onClick={logout}
              className="btn-quiet shrink-0">
              <LogOut className="w-4 h-4" /> Sign out{org ? ` · ${org}` : ''}
            </button>
          ) : null}
        </div>
      </div>

      {!signedIn && (
        <div className="col-span-12 panel">
          <h3 className="text-lg mb-1">Sign in</h3>
          <p className="text-sm text-desert-muted mb-4">
            You can check a file without an account. Saving it needs a sign-in.
          </p>
          {/* Five, five and two of the document's twelve. These read
              flex-1 min-w-[200px] - "whatever is left, and at least this
              much" - which is a width the layout discovered at runtime
              rather than one anybody chose. */}
          <div className="grid-doc gap-3">
            <input type="email" value={email} onChange={(e) => setEmail(e.target.value)}
              placeholder="Email" aria-label="Email" autoComplete="username"
              className="col-span-12 sm:col-span-5 field" />
            <input type="password" value={password} onChange={(e) => setPassword(e.target.value)}
              placeholder="Password" aria-label="Password" autoComplete="current-password"
              className="col-span-12 sm:col-span-5 field" />
            <button onClick={login} disabled={busy || !email || !password}
              className="btn-primary col-span-12 sm:col-span-2">
              <LogIn className="w-4 h-4" /> Sign in
            </button>
          </div>
        </div>
      )}

      <div className="col-span-12 panel">
        <div className="flex items-center justify-between mb-3">
          <h3 className="text-lg">Your file</h3>
          <div className="flex items-center gap-3">
            <button onClick={() => setRaw(JSON.stringify(EJEMPLO, null, 2))}
              className="link text-sm">
              See an example
            </button>
            <label className="link cursor-pointer text-sm">
              Upload a file
              <input type="file" accept=".json,application/json" className="sr-only"
                onChange={(e) => e.target.files?.[0] && readFile(e.target.files[0])} />
            </label>
          </div>
        </div>
        <textarea aria-label="Your data as JSON" value={raw} onChange={(e) => setRaw(e.target.value)} rows={12}
          spellCheck={false} placeholder="Paste the JSON with your players and your club"
          className="w-full px-3 py-2.5 font-mono text-[13px] leading-relaxed" />
        {parsed === undefined && raw.trim() && (
          <p className="text-sm text-flag mt-2 flex items-center gap-2">
            <AlertTriangle className="w-4 h-4" /> That text is not valid JSON.
          </p>
        )}
        <div className="flex gap-3 mt-4">
          <button onClick={validate} disabled={busy || !parsed}
            className="btn-quiet">
            Check
          </button>
          <button onClick={upload} disabled={busy || !parsed || !report || !vigente || !signedIn}
            className="btn-primary">
            <Upload className="w-4 h-4" /> Save to Kumü
          </button>
        </div>
        {report && !vigente && (
          <p className="text-sm text-desert-muted mt-3 flex items-start gap-2">
            <AlertTriangle className="w-4 h-4 mt-0.5 shrink-0" />
            This text has changed since it was checked. Check it again before
            saving: the last report described the previous version.
          </p>
        )}
        {error && (
          <p className="text-sm text-loss mt-3 flex items-start gap-2">
            <XCircle className="w-4 h-4 mt-0.5 shrink-0" /> {error}
          </p>
        )}
      </div>

      {report && vigente && (
        <div className="col-span-12 panel">
          <h3 className="text-lg mb-1">What this file unlocks</h3>
          <p className="text-sm text-desert-muted mb-4">
            {report.players_received} {report.players_received === 1 ? 'player' : 'players'}{report.club ? ` · ${report.club}` : ''}
          </p>
          <div className="grid gap-2 sm:grid-cols-2">
            {Object.entries(report.capabilities || {}).map(([key, cap]: any) => (
              <div key={key} className="flex items-start gap-2 p-3 rounded-lg bg-desert-panel">
                {cap.enabled
                  ? <CheckCircle2 className="w-4 h-4 text-gain mt-0.5 shrink-0" />
                  : <XCircle className="w-4 h-4 text-desert-faint mt-0.5 shrink-0" />}
                <div className="min-w-0">
                  <div className="text-sm font-medium text-desert-sand">{CAPABILITY_LABELS[key] ?? key.replace(/_/g, ' ')}</div>
                  <div className="text-[13px] text-desert-muted">{cap.requires}</div>
                </div>
              </div>
            ))}
          </div>
          {(report.warnings || []).length > 0 && (
            <div className="mt-4 p-3 rounded-xl bg-flag-wash border border-flag">
              {report.warnings.map((w: string, i: number) => (
                <p key={i} className="text-sm text-flag flex items-start gap-2">
                  <AlertTriangle className="w-4 h-4 mt-0.5 shrink-0" /> {w}
                </p>
              ))}
            </div>
          )}
          {!signedIn && (
            <p className="text-sm text-desert-muted mt-4">
              Sign in above to save it.
            </p>
          )}
        </div>
      )}

      {result && vigente && (
        <div className="col-span-12 panel border-l-4 border-desert-hair">
          <h3 className="text-lg mb-2">Loaded</h3>
          <p className="text-sm text-desert-muted">
            {result.result.players_written}{' '}
            {result.result.players_written === 1 ? 'player' : 'players'} saved
            {result.result.club
              ? ` · ${result.result.club.name} with ${result.result.club.squad_size} in the squad`
              : ''}
          </p>
          {result.result.positions_without_reference?.length > 0 && (
            <p className="text-sm text-flag mt-2">
              Not enough reference data to scale these positions:{' '}
              {result.result.positions_without_reference.join(', ')}. Their indices stay on the raw
              scale and are reported as such.
            </p>
          )}
        </div>
      )}
    </div>
  )
}

export default DataUpload
