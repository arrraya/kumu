"""Pre-demo battery: what manual exploration found, run every time.

A single afternoon of poking at the app with real client data turned up five
faults, two of them isolation leaks, in code that had already been audited. The
faults shared a shape — incomplete data, authenticated sessions, access across
tenants — so those are what this exercises.

It creates two throwaway client organisations, because every leak found so far
was "an anonymous visitor sees a client's data", and nobody had checked the case
that matters commercially: client A must not see client B.
"""
import sys
import time
import uuid

sys.path.insert(0, "backend")

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

# A server error is a failed check, not the end of the run: raised, the first
# 500 hid every check after it.
c = TestClient(app, raise_server_exceptions=False)
FALLOS = []
PASOS = []

# Exactly the organisation names this run created, so the cleanup can delete
# what it made and nothing else. Never a LIKE over "Smoke %": that would be a
# pattern loose enough to catch a real client who happened to be called one.
CREADAS = []


def check(nombre, condicion, detalle=""):
    (PASOS if condicion else FALLOS).append(nombre)
    marca = "ok  " if condicion else "FALLA"
    extra = "" if condicion else f" — {detalle}"
    print(f"  {marca} {nombre}{extra}")


def nuevo_cliente(etiqueta):
    nombre = f"Smoke {etiqueta} {uuid.uuid4().hex[:6]}"
    email = f"smoke-{etiqueta}-{uuid.uuid4().hex[:8]}@ejemplo.com"
    r = c.post("/api/v1/auth/signup", json={
        "organization_name": nombre,
        "email": email, "password": "contrasena-de-prueba-123",
    })
    if r.status_code != 201:
        raise SystemExit(f"no pude crear {etiqueta}: {r.status_code} {r.text[:200]}")
    # Recorded before the run proceeds, so a failure halfway still has
    # something to clean up.
    CREADAS.append(nombre)
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


# Children before parents: these three carry player and team references.
TABLAS_INQUILINO = (
    "scouting_reports", "player_team_matches", "squad_memberships",
    "benchmarks", "market_series", "players", "teams", "users",
)


def limpiar():
    """Delete the organisations this run created, and what hangs off them.

    The battery signs up two client organisations every time it runs, and it
    used to leave them there. Eight runs in one afternoon on 25 November left
    sixteen, sitting in the production database beside two real tenants - a
    test fixture that a client could have been shown.

    Scoped to the exact names in CREADAS, resolved to ids here, so nothing
    outside this run is reachable from this function. It runs from a finally,
    because a battery that cleans up only when it passes is a battery that
    leaves its mess exactly when something went wrong.
    """
    if not CREADAS:
        return
    from sqlalchemy import text

    from app.db.database import SessionLocal

    s = SessionLocal()
    try:
        ids = [fila[0] for fila in s.execute(
            text("SELECT id FROM organizations WHERE name = ANY(:n)"),
            {"n": CREADAS}).fetchall()]
        if not ids:
            return
        for tabla in TABLAS_INQUILINO:
            s.execute(
                text(f"DELETE FROM {tabla} WHERE organization_id = ANY(:ids)"),
                {"ids": ids})
        s.execute(text("DELETE FROM organizations WHERE id = ANY(:ids)"),
                  {"ids": ids})
        s.commit()
        print(f"\n== limpieza == {len(ids)} organizaciones de prueba eliminadas")
    except Exception as exc:  # noqa: BLE001 - the run's result matters more
        s.rollback()
        print(f"\n== limpieza == NO pude limpiar: {exc}")
        print("  quedaron en la base: " + ", ".join(CREADAS))
    finally:
        s.close()


def payload(etiqueta, completo=True):
    """A squad with one fully described player and, optionally, a bare one."""
    historial = [
        {"match_id": f"m{i}", "minutes": 90, "pass_completion": 0.8 + i * 0.01,
         "progressive_passes": 4 + i, "key_passes": 1, "tackles": 2, "goals": i % 2}
        for i in range(5)
    ]
    jugadores = [{
        "external_id": f"{etiqueta}-full", "name": f"Completo {etiqueta}",
        "position": "CM", "age": 25, "market_value": 800000, "nationality": "Chile",
        "metrics": {"passing": {"completion_rate": 0.85,
                                "progressive_passes_per_90": 5.0},
                    "defensive": {"tackles_per_90": 2.0}},
        "performance_history": historial,
    }]
    if not completo:
        # Every field the contract lets a client omit, omitted at once.
        jugadores.append({
            "external_id": f"{etiqueta}-thin", "name": f"Minimo {etiqueta}",
            "position": "ST",
            "metrics": {"shooting": {"goals_per_90": 0.4}},
            "performance_history": historial[:3],
        })
        # No match log and no price: what a client sends when all it has is
        # a name on a shortlist. Nothing here may be filled in by the report.
        jugadores.append({
            "external_id": f"{etiqueta}-bare", "name": f"Vacio {etiqueta}",
            "position": "CB",
        })
    return {
        "source": f"smoke-{etiqueta}",
        "club": {"external_id": f"{etiqueta}-club", "name": f"Club {etiqueta}",
                 "league": "Primera Division de Chile", "country": "Chile",
                 "budget": 1500000, "possession": 0.5, "pressing_intensity": 0.55,
                 "squad": [j["external_id"] for j in jugadores]},
        "players": jugadores,
    }


def ids_de(h, parcial):
    return [p["id"] for p in c.get("/api/v1/players/?limit=500", headers=h).json()
            if parcial in p["name"]]


def club_de(h, parcial):
    ids = [t["id"] for t in c.get("/api/v1/teams/?limit=200", headers=h).json()
           if parcial in t["name"]]
    return ids[0] if ids else None


def main():
    t0 = time.time()

    print("\n== preparacion ==")
    hA, hB = nuevo_cliente("A"), nuevo_cliente("B")
    rA = c.post("/api/v1/ingest/players", headers=hA, json=payload("A", completo=False))
    rB = c.post("/api/v1/ingest/players", headers=hB, json=payload("B"))
    check("carga del cliente A", rA.status_code == 200, rA.text[:120])
    check("carga del cliente B", rB.status_code == 200, rB.text[:120])

    print("\n== procedencia del precio ==")
    # The payload carries market_value 800000 of its own, so this exercises
    # the half of tests/test_price_source.py that cannot run without an
    # engine: a price the client supplied has to be stamped as the client's,
    # or the next pipeline run overwrites it with arithmetic and says
    # nothing. Read straight from the column, because the whole point is
    # what landed in the row rather than what the response said.
    from sqlalchemy import text as _sql

    from app.db.database import SessionLocal as _Session

    _s = _Session()
    try:
        filas = _s.execute(_sql(
            "SELECT name, market_value, market_value_source FROM players "
            "WHERE name = ANY(:n)"), {"n": ["Completo A", "Completo B"]}).fetchall()
        porNombre = {f[0]: (f[1], f[2]) for f in filas}
        for etiqueta in ("Completo A", "Completo B"):
            precio, origen = porNombre.get(etiqueta, (None, None))
            check(f"el precio de {etiqueta} se guarda como del cliente",
                  origen == "client",
                  f"origen {origen!r}, precio {precio!r}")
            check(f"y es el precio que mando el cliente ({etiqueta})",
                  precio is not None and abs(float(precio) - 800000.0) < 1.0,
                  f"precio {precio!r}")
    finally:
        _s.close()

    print("\n== aislamiento entre clientes ==")
    nombresA = {p["name"] for p in c.get("/api/v1/players/?limit=500", headers=hA).json()}
    nombresB = {p["name"] for p in c.get("/api/v1/players/?limit=500", headers=hB).json()}
    check("A ve lo suyo", "Completo A" in nombresA)
    check("B ve lo suyo", "Completo B" in nombresB)
    check("A NO ve jugadores de B", "Completo B" not in nombresA)
    check("B NO ve jugadores de A", "Completo A" not in nombresB)
    check("A NO ve el club de B", club_de(hA, "Club B") is None)
    pidA = ids_de(hA, "Completo A")[0]
    check("B NO lee un jugador de A por id",
          c.get(f"/api/v1/players/{pidA}", headers=hB).status_code == 404)
    rx = c.post("/api/v1/matches/calculate", headers=hB,
                json={"player_id": str(pidA), "team_ids": [], "min_score": 0})
    check("B NO calcula matching con un jugador de A",
          rx.status_code == 404, f"{rx.status_code} {rx.text[:120]}")
    # The batch analytics route looked its target club up by id with no
    # tenant scope, so this was reachable: B's own player against A's club,
    # which returns A's budget, formation, requirements and measured style
    # inside a full report. B's player on purpose - with A's player the
    # check could pass on the player guard and say nothing about the club.
    pidB = (ids_de(hB, "Completo B") or [None])[0]
    clubDeA = club_de(hA, "Club A")
    if pidB and clubDeA:
        ra = c.post("/api/v1/analytics/advanced", headers=hB, json={
            "type": "scouting_analysis", "player_ids": [pidB],
            "parameters": {"target_team_id": clubDeA}})
        check("B NO genera analytics contra el club de A",
              ra.status_code != 200 and "Club A" not in ra.text,
              f"{ra.status_code} {ra.text[:200]}")

    print("\n== tolerancia a datos incompletos ==")
    clubA = club_de(hA, "Club A")
    finos = ids_de(hA, "Minimo A")
    check("el jugador minimo se cargo", bool(finos))
    if finos and clubA:
        pid = finos[0]
        check("detalle del jugador minimo",
              c.get(f"/api/v1/players/{pid}", headers=hA).status_code == 200)
        rm = c.post("/api/v1/matches/calculate", headers=hA,
                    json={"player_id": str(pid), "team_ids": [], "min_score": 0})
        check("matching con jugador minimo", rm.status_code == 200, rm.text[:120])
        rr = c.post("/api/v1/reports/generate", headers=hA,
                    json={"player_id": str(pid), "team_id": str(clubA)})
        check("reporte con jugador minimo", rr.status_code == 200, rr.text[:120])
        if rr.status_code == 200:
            d = rr.json()
            # The return declines where the source carries no age: it reads
            # the projection's third year as the resale, and the projection
            # is a statement about career stage. This read roi_percentage
            # straight through, which was safe only while a return was
            # guaranteed. Against the thin player - who carries no age, which
            # is the whole point of him - it raised TypeError and took the
            # rest of the battery down with it.
            roi = d["market_analysis"].get("roi_analysis")
            if roi is None:
                check("sin edad el retorno declina y lo explica",
                      bool(d["market_analysis"].get("basis")),
                      "roi_analysis es None y market_analysis.basis esta vacio")
            else:
                check("el ROI no se dispara", roi["roi_percentage"] < 1000,
                      f"ROI {roi['roi_percentage']:.0f}%")
            hallazgos = d["executive_summary"]["key_findings"]
            # Findings carry their origin now. What matters is not the wording
            # but that an age the source never supplied is never presented as a
            # measurement: it must be marked as a decision.
            edad = [f for f in hallazgos
                    if "age" in (f.get("text", "") if isinstance(f, dict) else f).lower()]
            check("la edad ausente se declara como decision",
                  bool(edad) and all(
                      isinstance(f, dict) and f.get("origin") == "decided" for f in edad),
                  str(edad))
            if rm.status_code == 200 and rm.json():
                a = rm.json()[0]["offer"]["recommended"]
                b = d["market_analysis"]["current_market_value"]
                check("matching y reporte coinciden en el valor",
                      abs(a - b) < max(1.0, b * 0.01), f"{a} vs {b}")

    print("\n== jugador sin historial ni valor ==")
    vacios = ids_de(hA, "Vacio A")
    check("el jugador sin historial se cargo", bool(vacios))
    if vacios and clubA:
        pid = vacios[0]
        rm = c.post("/api/v1/matches/calculate", headers=hA,
                    json={"player_id": str(pid), "team_ids": [], "min_score": 0})
        check("matching sin market_value no da 500",
              rm.status_code != 500 and rm.status_code < 500,
              f"{rm.status_code} {rm.text[:160]}")
        rr = c.post("/api/v1/reports/generate", headers=hA,
                    json={"player_id": str(pid), "team_id": str(clubA)})
        check("reporte sin historial", rr.status_code == 200,
              f"{rr.status_code} {rr.text[:160]}")
        if rr.status_code == 200:
            d = rr.json()
            so = d["statistical_overview"]
            hallazgos = d["executive_summary"]["key_findings"]
            textos = [f.get("text", "") if isinstance(f, dict) else f for f in hallazgos]
            # A history the client never sent must not be counted, rated or
            # trended: build_player_data used to substitute five 7.0 matches.
            check("no inventa apariciones",
                  not any("appearances" in t and "Assessed on" in t for t in textos),
                  str([t for t in textos if "appearances" in t]))
            check("consistencia no evaluada sin historial",
                  so["consistency_rating"].get("score") is None,
                  str(so["consistency_rating"]))
            check("tendencia no evaluada sin historial",
                  so["form_trajectory"].get("direction") is None,
                  str(so["form_trajectory"]))
            cob = d["report_metadata"].get("data_coverage") or {}
            check("la cobertura declara historial e indice ausentes",
                  {"performance_history", "performance_index"}
                  <= set(cob.get("missing_fields", [])), str(cob))
            # The index never appears under its own name: a stand-in 70 shows
            # up as a fee priced from it. With no price and no index there is
            # nothing to price from, and the section has to say so.
            ma = d["market_analysis"]
            check("no tasa desde un indice inventado",
                  ma.get("current_market_value") is None,
                  f"valor {ma.get('current_market_value')}")
            # Without an index there is nothing to rank or compare against:
            # absent with a reason, never a 0 that reads as "worst of all".
            ca = d["comparison_analysis"]
            sq, lg = ca["squad_comparison"], ca["league_comparison"]
            check("comparacion con plantel ausente, no 0",
                  sq.get("performance_improvement_pct") is None
                  and bool(sq.get("basis")), str(sq))
            check("comparacion con liga ausente, no 0",
                  lg.get("positional_percentile") is None
                  and bool(lg.get("basis")), str(lg))

            # The exports read the same report; None must not break them.
            rid = d["report_metadata"].get("report_id")
            for metodo, ruta in (("get", f"/api/v1/reports/{rid}/pdf"),
                                 ("post", f"/api/v1/reports/{rid}")):
                rp = getattr(c, metodo)(ruta, headers=hA)
                check(f"PDF sin historial ({metodo.upper()} {ruta.split('/', 4)[-1]})",
                      rp.status_code == 200
                      and rp.content[:4] == b"%PDF",
                      f"{rp.status_code} {rp.text[:160] if rp.status_code != 200 else ''}")

            # The coverage badge is computed from the player before defaults
            # and must be SAVED, not just returned once. It used to be added
            # after the commit, where an in-place mutation of a JSON column
            # is not tracked, so a report fetched by GET came back without it.
            rget = c.get(f"/api/v1/reports/{rid}", headers=hA)
            cobget = (rget.json().get("report_metadata") or {}).get("data_coverage") or {}
            check("la cobertura sobrevive al GET del reporte",
                  rget.status_code == 200
                  and {"performance_history", "performance_index"}
                  <= set(cobget.get("missing_fields", [])),
                  f"{rget.status_code} {cobget}")

        # The analytics routes build the same player data by another path.
        for tipo in ("performance_comparison", "team_fit_analysis",
                     "scouting_analysis", "statistical_summary"):
            ra = c.post("/api/v1/analytics/advanced", headers=hA, json={
                "type": tipo, "player_ids": [pid],
                "parameters": {"target_team_id": clubA}})
            check(f"analytics {tipo} sin historial",
                  ra.status_code == 200, f"{ra.status_code} {ra.text[:160]}")
        rpred = c.post("/api/v1/analytics/predict", headers=hA,
                       json={"player_id": pid, "team_id": clubA})
        check("analytics predict sin historial",
              rpred.status_code == 200, f"{rpred.status_code} {rpred.text[:160]}")

    print("\n== sesion ==")
    check("anonimo lee la referencia publica",
          len(c.get("/api/v1/players/?limit=20").json()) > 0)
    check("token invalido cae a anonimo sin romper",
          c.get("/api/v1/auth/me",
                headers={"Authorization": "Bearer basura"}).json()
          .get("authenticated") is False)
    check("anonimo no puede escribir",
          c.post("/api/v1/ingest/players", json=payload("X")).status_code == 401)

    print(f"\n== resumen == {len(PASOS)} ok, {len(FALLOS)} fallas, {time.time()-t0:.1f}s")
    for f in FALLOS:
        print(f"  FALLA: {f}")
    return 1 if FALLOS else 0


if __name__ == "__main__":
    try:
        codigo = main()
    finally:
        limpiar()
    sys.exit(codigo)
