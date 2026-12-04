"""
Kumü — a price the client gave us survives a pipeline run
==========================================================

    python3 tests/test_price_source.py
    export KUMU_TEST_DATABASE_URL=postgresql://…/kumu_test   # for the DB half

WHY
---
Two writers put a number in `players.market_value` and neither left a mark.
`pipeline/load.py` derives it from the performance index - a declared
estimate. `ingest_service.py` writes the price the client's own record
carried - a measurement. Both said `market_value = EXCLUDED.market_value`,
so whichever ran last won, and the row could not say which had.

In practice the pipeline runs on a schedule and the client does not, so the
losing side was always the client: a price somebody actually paid for,
overwritten by arithmetic, in silence, on the next load. The report then
priced a transfer on it and called it measured.

`market_value_source` makes the two tellable apart. The precedence rule
that protects the client's price is split across two UPSERTs that cannot
share a constant - `load.py` is standalone, `ingest_service.py` is inside
the app - so what keeps them honest is this file, running both real
statements against a real engine in the order that produced the bug.

Both statements are imported, never retyped. A test that asserts against
its own copy of the SQL asserts nothing.
"""

import json
import os
import sys
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "backend"))
sys.path.insert(0, os.path.join(REPO, "pipeline"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import dbfixture  # noqa: E402
import pricing  # noqa: E402

try:
    DISPONIBLE = dbfixture.available()
    RAZON = dbfixture.SKIP_REASON
except dbfixture.UnsafeTestDatabase as error:  # pragma: no cover
    DISPONIBLE = False
    RAZON = "refused: %s" % error


class TheFormulaIsPure(unittest.TestCase):
    """The migration's whole method rests on this: recompute the estimate
    and a row that matches was written by Kumü."""

    def test_the_same_index_always_gives_the_same_euros(self):
        indice = {"value": 73.5, "trend": 0.4}
        self.assertEqual(pricing.estimate_market_value(indice),
                         pricing.estimate_market_value(dict(indice)))

    def test_no_index_is_the_floor_not_a_crash(self):
        self.assertEqual(pricing.estimate_market_value(None), 5_000_000.0)

    def test_the_estimate_is_capped(self):
        self.assertLessEqual(
            pricing.estimate_market_value({"value": 100, "trend": 10}),
            120_000_000)

    def test_a_different_index_gives_a_different_price(self):
        self.assertNotEqual(pricing.estimate_market_value({"value": 60}),
                            pricing.estimate_market_value({"value": 80}))


class OnlyAClientPriceCountsAsMeasured(unittest.TestCase):
    """`_declared_price` is the one place that reads the column. Before the
    column existed a second copy of this condition was written by hand in
    the budget findings; it is gone, and this is the truth table it has to
    keep."""

    @classmethod
    def setUpClass(cls):
        from app.services.scouting_report_generator import (
            ScoutingReportGenerator,
        )
        cls.g = ScoutingReportGenerator()

    def test_a_client_price_is_a_measurement(self):
        self.assertTrue(self.g._declared_price({"market_value_source": "client"}))

    def test_case_does_not_decide_it(self):
        self.assertTrue(self.g._declared_price({"market_value_source": "CLIENT"}))

    def test_kumus_own_estimate_is_not(self):
        self.assertFalse(
            self.g._declared_price({"market_value_source": "kumu_estimate"}))

    def test_unknown_provenance_is_not_a_measurement_either(self):
        # NULL is a different claim from 'kumu_estimate' - nobody recorded
        # where this came from - but it is not evidence of measurement, and
        # the report must not price a transfer as if it were.
        self.assertFalse(self.g._declared_price({"market_value_source": None}))
        self.assertFalse(self.g._declared_price({}))
        self.assertFalse(self.g._declared_price(None))


@unittest.skipUnless(DISPONIBLE, RAZON)
class ThePipelineDoesNotOverwriteAClientPrice(unittest.TestCase):
    """The bug, reproduced in the order that produced it, with both real
    statements."""

    CLIENTE = 9_500_000.0

    @classmethod
    def setUpClass(cls):
        cls._ctx = dbfixture.database()
        cls.db, cls.models = cls._ctx.__enter__()
        from app.services import ingest_service
        cls.ingest_sql = ingest_service.UPSERT_PLAYERS
        from sqlalchemy import text
        cls.text = text
        fila = cls.db.execute(text(
            "SELECT id FROM organizations ORDER BY id LIMIT 1")).first()
        cls.org = fila[0] if fila else None

    @classmethod
    def tearDownClass(cls):
        cls._ctx.__exit__(None, None, None)

    # --- the two real statements, with the params each one expects --------

    INDICE = {"value": 71.0, "trend": 0.2}

    def correr_pipeline(self, external_id, precio=None):
        """What `pipeline/load.py` does, using its own statement."""
        self.db.execute(self.text(pricing.UPSERT_PLAYERS), {
            "external_id": external_id,
            "name": "Precedence Test",
            "age": None,
            "position": "ST",
            "nationality": "CL",
            "current_team": "Test FC",
            "market_value": (pricing.estimate_market_value(self.INDICE)
                             if precio is None else precio),
            "performance_index": json.dumps(self.INDICE),
            "metrics": json.dumps({}),
            "performance_history": json.dumps([]),
            "spatial_profile": json.dumps(None),
        })
        self.db.commit()

    def correr_ingesta(self, external_id, precio):
        """What `ingest_service.ingest` does, using its own statement. The
        stamp is computed exactly as `prepare_player` computes it."""
        self.db.execute(self.text(self.ingest_sql), {
            "external_id": external_id,
            "source": "test-client",
            "name": "Precedence Test",
            "position": "ST",
            "nationality": "CL",
            "current_team": "Test FC",
            "age": None,
            "market_value": precio,
            "market_value_source": "client" if precio is not None else None,
            "performance_index": json.dumps(self.INDICE),
            "metrics": json.dumps({}),
            "performance_history": json.dumps([]),
            "organization_id": self.org,
        })
        self.db.commit()

    def leer(self, external_id):
        fila = self.db.execute(self.text(
            "SELECT market_value, market_value_source FROM players "
            "WHERE external_id = :e"), {"e": external_id}).first()
        return (float(fila[0]) if fila and fila[0] is not None else None,
                fila[1] if fila else None)

    # --- the tests --------------------------------------------------------

    def test_the_pipeline_stamps_its_own_estimate(self):
        self.correr_pipeline("prec-1")
        precio, origen = self.leer("prec-1")
        self.assertEqual(origen, "kumu_estimate")
        self.assertAlmostEqual(
            precio, pricing.estimate_market_value(self.INDICE), places=2)

    def test_a_client_price_replaces_the_estimate_and_says_so(self):
        self.correr_pipeline("prec-2")
        self.correr_ingesta("prec-2", self.CLIENTE)
        self.assertEqual(self.leer("prec-2"), (self.CLIENTE, "client"))

    def test_the_next_pipeline_run_leaves_it_alone(self):
        """This is the bug. Before the CASE in the UPSERT, the scheduled
        load put its own arithmetic back over a price somebody paid for."""
        self.correr_pipeline("prec-3")
        self.correr_ingesta("prec-3", self.CLIENTE)
        self.correr_pipeline("prec-3")
        self.assertEqual(
            self.leer("prec-3"), (self.CLIENTE, "client"),
            "the pipeline overwrote a client price - the CASE in "
            "pricing.UPSERT_PLAYERS is what prevents this")

    def test_many_pipeline_runs_still_leave_it_alone(self):
        self.correr_ingesta("prec-4", self.CLIENTE)
        for _ in range(3):
            self.correr_pipeline("prec-4")
        self.assertEqual(self.leer("prec-4"), (self.CLIENTE, "client"))

    def test_a_payload_that_omits_the_price_is_not_retracting_it(self):
        """Silence is not retraction. A client re-sending a roster without
        prices must not demote the price they sent last week."""
        self.correr_ingesta("prec-5", self.CLIENTE)
        self.correr_ingesta("prec-5", None)
        self.assertEqual(self.leer("prec-5"), (self.CLIENTE, "client"))

    def test_a_player_the_client_never_priced_keeps_the_estimate(self):
        self.correr_pipeline("prec-6")
        self.correr_ingesta("prec-6", None)
        precio, origen = self.leer("prec-6")
        self.assertEqual(origen, "kumu_estimate")
        self.assertAlmostEqual(
            precio, pricing.estimate_market_value(self.INDICE), places=2)

    def test_a_client_who_never_sent_a_price_leaves_provenance_unknown(self):
        """No price from anybody: NULL, not a stamp. The next pipeline run
        is what fills it, and until then the row says it does not know."""
        self.correr_ingesta("prec-7", None)
        self.assertEqual(self.leer("prec-7"), (None, None))


if __name__ == "__main__":
    unittest.main(verbosity=2)
