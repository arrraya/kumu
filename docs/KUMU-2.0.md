# Kumu 2.0

This branch (`v2`) is the 2.0 line of development. Kumu 1.0 — the negotiation and
scouting tool — is frozen at the `kumu-1.0` tag, stays on `main` and in
production, and waits for its original database. Nothing here touches that.

## What 2.0 is for
Integrating live football data providers (the README roadmap's "Integration with
live data APIs") and implementing canonical metrics with declared provenance,
using **football-docs** (docs.football) as the method core.

## Rules that protect 1.0
- `main` = Kumu 1.0, production. Do not merge experimental 2.0 work into it until
  it is proven.
- 2.0 uses its OWN database. `DATABASE_URL` here must never point at the
  production (1.0) database — experiments would touch real data. See `.env.v2.example`.
- The `kumu-1.0` tag is the guaranteed return point.

## The internal "stay current" system
- football-docs is wired as an MCP server in this project
  (`claude mcp add football-docs -- npx -y football-docs`, Node 22.13+). It is a
  development tool, never a runtime dependency — it stays out of requirements.txt.
- Version in use: **v0.17.14**. Re-check for newer periodically (`request_update`
  to flag outdated provider docs).
- Every metric records its origin in `docs/metric-provenance.md`.

## Background (maintained in brain)
- Split strategy and roadmap: `wiki/kumu-2.0.md`
- football-docs research and the data-intelligence core: `wiki/kumu-data-intelligence.md`
