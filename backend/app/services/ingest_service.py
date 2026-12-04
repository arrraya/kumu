"""Turning a client's payload into Kumu players.

The engine never depended on any provider, and this is where that pays off: a
payload that satisfies the contract becomes players, squads and indices without
the pipeline being involved at all.

One decision shapes the rest. A performance index is only meaningful against a
population, and a client uploading thirty players has no population of their own
— three strikers is not a distribution. So the SCALE comes from the reference
tenant and the client's players are measured against it. That makes one client's
numbers comparable to another's, and it is what makes the shared reference set
an asset rather than a demo.
"""
import hashlib
import json
from typing import Any, Dict, List, NamedTuple, Optional, Tuple

import numpy as np
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core import scoring
from app.db import models
from app.schemas.ingest import IngestPayload, PlayerRecord

MIN_PEERS_FOR_SCALE = scoring.MIN_PEERS_FOR_SCALE


def stable_external_id(source: str, org_id: int, client_id: str) -> str:
    """An id that survives re-imports and never collides across tenants.

    Two clients may legitimately use the same internal identifier for different
    players, so the tenant is part of the key. Deterministic, so re-uploading
    updates a player instead of duplicating him.
    """
    raw = f"{source}|{org_id}|{client_id}".strip().lower()
    return f"{source[:12]}_{hashlib.sha1(raw.encode('utf-8')).hexdigest()[:16]}"


class Reference(NamedTuple):
    """The population an index was placed against, and its identity.

    An index is not an absolute mark. 70 means "where the typical player
    of this position sits", and ten points is roughly a deviation, so the
    number only means anything alongside the population that produced it.
    When the reference changed - the public organisation went from 307 to
    335 the day twenty-eight goalkeepers were loaded - every index written
    before it kept its digits and lost its meaning, and nothing on the
    page said so.

    With two clients it stops being subtle: one scaled against 335 and the
    other against 835 are not on the same scale, and a scout comparing two
    reports would be comparing two different yardsticks without being told.

    So each index carries this stamp, and the report declares it. The
    identity has to be a property of the POPULATION and not of the moment
    the code ran: `renormalise` decides whether a row changed by comparing
    what it would write against what is there, so a stamp holding "now"
    would mark every player as reindexed on every load, every day, for
    nothing.
    """

    scales: Dict[str, Tuple[float, float]]
    population: int
    peers: Dict[str, int]
    as_of: Optional[str]
    fingerprint: str

    def stamp(self, position: Optional[str]) -> Optional[Dict[str, Any]]:
        """What travels on one player's index."""
        if not position or position not in self.scales:
            return None
        return {
            "peers": self.peers.get(position, 0),
            "population": self.population,
            "as_of": self.as_of,
            "fingerprint": self.fingerprint,
        }


def reference_scales(db: Session, org_ids: List[int]) -> Reference:
    """Mean and spread of the reference population's raw index, per position.

    Reads `raw_value` where present: that is the figure before normalisation,
    and normalising against already-normalised numbers would compress the scale
    a second time.
    """
    rows = db.execute(text("""
        SELECT position,
               COALESCE(
                   (performance_index->>'raw_value')::float,
                   (performance_index->>'value')::float
               ) AS v,
               updated_at
        FROM players
        WHERE COALESCE(performance_index->>'raw_value',
                       performance_index->>'value') IS NOT NULL
          AND organization_id IN :org_ids
    """).bindparams(), {"org_ids": tuple(org_ids)}).fetchall()

    by_position: Dict[str, List[float]] = {}
    latest = None
    for position, value, updated in rows:
        if position and value is not None:
            by_position.setdefault(position, []).append(float(value))
        if updated is not None and (latest is None or updated > latest):
            latest = updated

    scales, peers = {}, {}
    for position, values in by_position.items():
        if len(values) >= MIN_PEERS_FOR_SCALE:
            spread = float(np.std(values))
            scales[position] = (float(np.mean(values)), spread if spread > 0 else 1.0)
            peers[position] = len(values)

    # Of the scale itself, not of the clock. Two loads over the same rows
    # produce the same digest; one added player changes it. That is what
    # makes a stored index comparable to a live one - or provably not.
    material = json.dumps(
        [[k, round(scales[k][0], 4), round(scales[k][1], 4), peers[k]]
         for k in sorted(scales)],
        separators=(",", ":"),
    )
    return Reference(
        scales=scales,
        population=sum(len(v) for v in by_position.values()),
        peers=peers,
        as_of=latest.date().isoformat() if latest is not None else None,
        fingerprint=hashlib.sha1(material.encode()).hexdigest()[:8],
    )


def _apply_scale(raw: float, scale: Optional[Tuple[float, float]],
                 reference: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Place a raw index on the shared scale, tails compressed not clipped.

    `reference` is the stamp of the population the scale came from, so the
    figure carries the thing it is relative to. Omitted, the result is what
    it always was: callers that have no population to name - the tests that
    hand it a bare mean and spread - are not made to invent one.
    """
    if not scale:
        # No reference for this position: report the raw figure and say so,
        # rather than inventing a scale from too few peers.
        return {"value": round(raw, 1), "raw_value": round(raw, 1), "scaled": False}
    mean, spread = scale
    z = (raw - mean) / spread
    out: Dict[str, Any] = {
        "value": round(70.0 + 30.0 * float(np.tanh(z / 2.5)), 1),
        "raw_value": round(raw, 1),
        "scaled": True,
    }
    if reference:
        out["reference"] = reference
    return out


def renormalise(db: Session, org_id: int, org_ids: List[int]) -> Dict[str, Any]:
    """Put every index in a tenant back on the scale of the final population.

    An index has two halves. `raw_value` comes from a player's own match
    log and is his alone: load him first or last, it does not move.
    `value` is that figure placed against his positional peers, and the
    peers are whoever is in the database at the moment he is written.

    `ingest` is called once per club, and `reference_scales` was read
    afresh each time, over the tenant's own rows as well as the reference
    population. So the first club of a load was scaled against an empty
    tenant and the eighth against the seven before it, and loading the
    same file twice gave different numbers - 101 A-League players came
    back with centre-backs spanning 44.2 to 73.4 one day and 45.7 to 75.7
    the next, from an identical file. A player's index is supposed to be
    a property of the player and his peers, not of the order the loader
    happened to visit the clubs in.

    Running this at the end of every ingest makes the final state a pure
    function of the final population. It is idempotent because
    `reference_scales` reads `raw_value`, never `value`: normalising
    already-normalised numbers would compress the scale a second time,
    and the query was written to avoid exactly that.
    """
    reference = reference_scales(db, org_ids)
    rows = db.execute(text("""
        SELECT id, position, performance_index
        FROM players
        WHERE organization_id = :org_id
          AND (performance_index->>'raw_value') IS NOT NULL
    """), {"org_id": org_id}).fetchall()

    changed, moved = 0, {}
    for player_id, position, index in rows:
        if not isinstance(index, dict):
            continue
        fresh = _apply_scale(float(index["raw_value"]),
                             reference.scales.get(position),
                             reference.stamp(position))
        if all(index.get(k) == v for k, v in fresh.items()):
            continue
        before = index.get("value")
        db.execute(text("""
            UPDATE players SET performance_index = CAST(:index AS JSON)
            WHERE id = :id
        """), {"index": json.dumps({**index, **fresh}), "id": player_id})
        changed += 1
        if position and before is not None:
            shift = abs(float(fresh["value"]) - float(before))
            moved[position] = max(moved.get(position, 0.0), shift)

    db.commit()
    return {
        "reindexed": changed,
        "of": len(rows),
        "largest_move": {k: round(v, 1) for k, v in sorted(moved.items())},
    }


def prepare_player(record: PlayerRecord, reference: "Reference",
                   source: str, org_id: int) -> Optional[Dict[str, Any]]:
    """Derive everything Kumu computes for itself from what the client supplied."""
    position = scoring.normalize_position(record.position)
    if not position:
        return None

    history = [h.model_dump(exclude_none=True) for h in record.performance_history]
    # The provider's own position name, not the normalised code: Kumu keeps
    # PROVIDER_GROUP_OVERRIDE because label and rating group answer different
    # questions - a Right Midfield is labelled RW for want of an RM, but
    # defends like a midfielder. Normalising first threw the raw name away, so
    # the override never fired on this path and every RM and LM a client
    # loaded was rated as a winger. pipeline/metrics.py passes the raw name
    # and the reference population was rated with the override live, so the
    # two populations were on different yardsticks while the percentiles
    # compared them to each other.
    history = scoring.rate_history(history, record.position)

    raw = scoring.raw_index(history)
    index = None
    if raw:
        scaled = _apply_scale(raw["value"], reference.scales.get(position),
                              reference.stamp(position))
        index = {**raw, **scaled}

    metrics = record.metrics.model_dump(exclude_none=True)

    return {
        "external_id": stable_external_id(source, org_id, record.external_id),
        # Declared, not inferred from the identifier's prefix. The prefix is
        # the source truncated to twelve characters, which is a hint; this
        # is the fact.
        "source": source,
        "name": record.name,
        "position": position,
        "nationality": record.nationality,
        "current_team": record.current_team,
        "age": record.age,
        "market_value": record.market_value,
        # Stamped here because this is the only place that can know: the
        # record either carried its own price or it did not. A later payload
        # that omits the price is not a payload retracting it, so the UPSERT
        # below keeps whatever provenance the row already had.
        "market_value_source": "client" if record.market_value is not None else None,
        "performance_index": index,
        "metrics": metrics,
        "performance_history": history,
        "organization_id": org_id,
    }


UPSERT_PLAYERS = """
            INSERT INTO players (external_id, name, age, position, nationality,
                                 current_team, market_value, market_value_source,
                                 performance_index,
                                 metrics, performance_history, organization_id,
                                 source)
            VALUES (:external_id, :name, :age, :position, :nationality,
                    :current_team, :market_value, :market_value_source,
                    CAST(:performance_index AS JSON), CAST(:metrics AS JSON),
                    CAST(:performance_history AS JSON), :organization_id,
                    :source)
            ON CONFLICT (external_id) DO UPDATE SET
                source = EXCLUDED.source,
                name = EXCLUDED.name, age = EXCLUDED.age,
                position = EXCLUDED.position, nationality = EXCLUDED.nationality,
                current_team = EXCLUDED.current_team,
                -- COALESCE, not EXCLUDED: a payload that says nothing about
                -- the price leaves both the price and its provenance alone.
                market_value = COALESCE(EXCLUDED.market_value,
                                        players.market_value),
                market_value_source = COALESCE(EXCLUDED.market_value_source,
                                               players.market_value_source),
                performance_index = EXCLUDED.performance_index,
                metrics = EXCLUDED.metrics,
                performance_history = EXCLUDED.performance_history,
                updated_at = NOW()
"""
"""The statement the ingest runs, named so a test can run the same
one beside the pipeline's. Between them they decide who owns a
price, and that decision is only as good as a test that exercises
both halves against a real engine."""


def ingest(db: Session, payload: IngestPayload, org_id: int,
           org_ids: List[int]) -> Dict[str, Any]:
    """Write a payload into the caller's tenant and report what landed."""

    reference = reference_scales(db, org_ids)
    prepared, skipped = [], []
    for record in payload.players:
        row = prepare_player(record, reference, payload.source, org_id)
        (prepared if row else skipped).append(row or record.external_id)

    db.execute(text(
        "CREATE UNIQUE INDEX IF NOT EXISTS players_external_id_key "
        "ON players (external_id)"
    ))

    for row in prepared:
        db.execute(text(UPSERT_PLAYERS), {
            **row,
            # SQL NULL, not the JSON value null. json.dumps(None) is the
            # string "null", which CAST(... AS JSON) stores as a JSON null -
            # a value, not an absence. It passes every
            # `performance_index IS NOT NULL` filter in the codebase and
            # then COALESCEs to 0, so a player Kumu declined to rate joined
            # the percentile population as the worst in it.
            "performance_index": (json.dumps(row["performance_index"])
                                  if row["performance_index"] else None),
            "metrics": json.dumps(row["metrics"]),
            "performance_history": json.dumps(row["performance_history"]),
        })

    club_result = None
    if payload.club:
        club_result = _ingest_club(db, payload, org_id)

    db.commit()

    # After the rows land, not before: a player written in this payload is
    # part of the population the whole tenant is measured against.
    rescaled = renormalise(db, org_id, org_ids)

    unscaled = [p["name"] for p in prepared
                if p["performance_index"] and not p["performance_index"].get("scaled")]

    return {
        "players_written": len(prepared),
        "players_skipped": skipped,
        "rescaled": rescaled,
        "club": club_result,
        "positions_without_reference": sorted({
            p["position"] for p in prepared
            if p["performance_index"] and not p["performance_index"].get("scaled")
        }),
        "unscaled_players": unscaled[:10],
    }


def _ingest_club(db: Session, payload: IngestPayload, org_id: int) -> Dict[str, Any]:
    """Create or update the buying club and its squad."""
    club = payload.club
    external_id = stable_external_id(payload.source, org_id, club.external_id)

    style = {}
    if club.possession is not None:
        style["possession"] = club.possession
    if club.pressing_intensity is not None:
        style["pressing_intensity"] = club.pressing_intensity

    db.execute(text(
        "CREATE UNIQUE INDEX IF NOT EXISTS teams_external_id_key "
        "ON teams (external_id)"
    ))
    db.execute(text("""
        INSERT INTO teams (external_id, name, league, country, budget, formation,
                           playing_style, requirements, team_type,
                           organization_id, created_at, source)
        VALUES (:external_id, :name, :league, :country, :budget, :formation,
                CAST(:playing_style AS JSON), CAST(:requirements AS JSON),
                'club', :organization_id, NOW(), :source)
        ON CONFLICT (external_id) DO UPDATE SET
            source = EXCLUDED.source,
            name = EXCLUDED.name, league = EXCLUDED.league,
            country = EXCLUDED.country, budget = EXCLUDED.budget,
            formation = EXCLUDED.formation,
            playing_style = EXCLUDED.playing_style
    """), {
        "external_id": external_id, "name": club.name, "league": club.league,
        "country": club.country, "budget": club.budget,
        "formation": club.formation or "4-3-3",
        "playing_style": json.dumps(style),
        "requirements": json.dumps({}),
        "organization_id": org_id,
        "source": payload.source,
    })

    # Scoped on the tenant as well as the key. stable_external_id already
    # salts the id with org_id so a collision is not reachable today, but a
    # lookup that is safe only because of how its key happens to be built is
    # one refactor away from not being safe at all.
    team = db.query(models.Team).filter(
        models.Team.external_id == external_id,
        models.Team.organization_id == org_id,
    ).first()
    if not team:
        return {"name": club.name, "squad_size": 0}

    squad_ids = [stable_external_id(payload.source, org_id, p) for p in club.squad]
    members = []
    if squad_ids:
        members = db.query(models.Player).filter(
            models.Player.external_id.in_(squad_ids),
            models.Player.organization_id == org_id,
        ).all()

        # Re-importing a squad closes the spells it replaces instead of
        # wiping them, so a client's own history builds up import by import.
        from datetime import datetime as _dt

        db.query(models.SquadMembership).filter(
            models.SquadMembership.team_id == team.id,
            models.SquadMembership.organization_id == org_id,
            models.SquadMembership.left_at.is_(None),
        ).update({"left_at": _dt.utcnow()}, synchronize_session=False)

        for player in members:
            db.add(models.SquadMembership(
                player_id=player.id, team_id=team.id,
                source="client", organization_id=org_id,
            ))

    # The club's level is read from the squad rather than declared, the same
    # way positional need is.
    if club.expected_index is None and members:
        indices = [(p.performance_index or {}).get("value") for p in members]
        inferred = scoring.infer_expected_index([i for i in indices if i])
        if inferred:
            # Merged, not replaced, and scoped to the tenant.
            #
            # This wrote {"expected_index": N} over the whole requirements
            # column. Anything else living there went with it - including
            # "positions", the club's declared positional needs, which the
            # tactical section now reads to say whether a club actually
            # wants a player in this role. Inferring one field is no reason
            # to drop the others.
            current = dict(team.requirements or {})
            current["expected_index"] = inferred
            db.execute(text(
                "UPDATE teams SET requirements = CAST(:req AS JSON) "
                "WHERE id = :id AND organization_id = :oid"
            ), {"req": json.dumps(current), "id": team.id, "oid": org_id})

    return {
        "name": club.name,
        "team_id": team.id,
        "squad_size": len(members),
        "expected_index": club.expected_index,
    }
