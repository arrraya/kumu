"""
Kumü — the one price formula, and the one statement that writes it
===================================================================

Not a script. Imported by `pipeline/load.py`, by the migration, and by the
tests.

WHY IT LIVES ALONE
------------------
Both of these used to sit inside `load.py`, which imports statsbombpy and
tqdm at module level. That made them unreachable to anything that does not
want a scraping stack: the migration that has to recompute the estimate to
tell a Kumü price from a client's, and the test that has to run the real
UPSERT rather than a copy of it. A formula copied into a migration is the
project's oldest failure mode - one rule in two places, one of them frozen -
so the formula moved instead of being copied.

`estimate_market_value` is pure: the same index always gives the same euros.
That is what lets the migration prove, row by row, which prices Kumü wrote.
"""


def estimate_market_value(perf_index: dict | None) -> float:
    """Kumu-estimated market value (euros) derived from performance index.

    Simple, transparent model: base 5M, up to ~80M for elite index values,
    small bonus for positive trend. This is a product feature (declared
    estimate), not scraped market data.
    """
    if not perf_index:
        return 5_000_000.0
    value = perf_index["value"]            # 0-100
    trend = perf_index.get("trend", 0.0)
    base = 5_000_000 + (max(0.0, value - 50) ** 1.8) * 90_000
    trend_bonus = max(0.0, trend) * 2_000_000
    return round(min(base + trend_bonus, 120_000_000), 0)


UPSERT_PLAYERS = """
                INSERT INTO players (external_id, name, age, position, nationality,
                                     current_team, market_value, market_value_source,
                                     performance_index,
                                     metrics, performance_history, spatial_profile)
                VALUES (:external_id, :name, :age, :position, :nationality,
                        :current_team, :market_value, 'kumu_estimate',
                        CAST(:performance_index AS JSON),
                        CAST(:metrics AS JSON),
                        CAST(:performance_history AS JSON),
                        CAST(:spatial_profile AS JSON))
                ON CONFLICT (external_id) DO UPDATE SET
                    name = EXCLUDED.name,
                    age = EXCLUDED.age,
                    position = EXCLUDED.position,
                    nationality = EXCLUDED.nationality,
                    current_team = EXCLUDED.current_team,
                    -- A price the client supplied outranks one Kumu derived.
                    -- Before this the pipeline overwrote it on every run and
                    -- left no trace, because both were a bare Float.
                    market_value = CASE
                        WHEN players.market_value_source = 'client'
                        THEN players.market_value
                        ELSE EXCLUDED.market_value END,
                    market_value_source = CASE
                        WHEN players.market_value_source = 'client'
                        THEN 'client'
                        ELSE 'kumu_estimate' END,
                    performance_index = EXCLUDED.performance_index,
                    metrics = EXCLUDED.metrics,
                    spatial_profile = EXCLUDED.spatial_profile,
                    performance_history = EXCLUDED.performance_history,
                    updated_at = NOW()
"""
"""The statement the pipeline runs, named so a test can run the same
one. The precedence rule lives inside it: a price the client supplied
survives a pipeline run, and only this constant decides that."""
