"""
Kumü — nothing is fetched by id without the caller's scope
===========================================================

    python3 tests/test_tenancy_scope.py

A row fetched by id alone belongs to whoever asks for it. `get_scoped`
exists so that a row owned by another tenant comes back as None and the
caller's existing "not found" path covers it - a client cannot even tell
another tenant's ids apart from ids that do not exist.

Two functions ignored it while taking `org_ids` as a parameter, and
between them they put three endpoints behind the same back door, all of
which take a club id straight from the request body:

    POST /analytics/advanced   type=scouting_analysis
    POST /analytics/advanced   type=team_fit_analysis
    POST /analytics/predict

A signed-in client could name another tenant's club and receive scouting
reports and fit scores computed against its budget, formation, declared
requirements and measured style. The financial component is a ratio
against that budget, so the breakdown carried the figure out even where
the report did not.

`tests/smoke.py` now exercises the first of those against a real engine,
with B's own player and A's club so that a pass cannot be the player
guard doing the work. This file is the cheaper half: it reads the source
and fails on the SHAPE, so the next one is caught wherever it is written
rather than only where the battery happens to look.

It is a smoke alarm, not a proof. It matches text, so a lookup written
in some shape it does not recognise will slip past - which is why the
battery check exists beside it.
"""
import os
import re
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAIZ = os.path.join(REPO, "backend", "app")

# Two places where a bare fetch by id is correct, and the reason in each
# case, because "it is a false positive" is exactly what gets said about
# the real one.
#
#   db/tenancy.py      implements the scoped fetch itself.
#   core/security.py   resolves a signed token's `sub` to its user. The id
#                      comes from a JWT this server signed, never from a
#                      request body, and there is no scope to apply yet:
#                      this lookup is what establishes it.
PERMITIDOS = {
    os.path.join("db", "tenancy.py"),
    os.path.join("core", "security.py"),
}

SALTAR = ("__pycache__", ".venv", "site-packages")

# A fetch by primary key: models.<Model>.id == something.
POR_ID = re.compile(r"models\.(\w+)\.id\s*==")
# What makes it scoped: the tenant column, the scope helpers, or org_ids
# in the same statement.
ALCANCE = re.compile(r"organization_id|get_scoped|\bscope\(|owned_by|org_ids")


def fuentes():
    for carpeta, dirs, archivos in os.walk(RAIZ):
        dirs[:] = [d for d in dirs if d not in SALTAR]
        for nombre in sorted(archivos):
            if not nombre.endswith(".py"):
                continue
            ruta = os.path.join(carpeta, nombre)
            rel = os.path.relpath(ruta, RAIZ)
            if rel in PERMITIDOS:
                continue
            with open(ruta, encoding="utf-8") as h:
                yield rel, h.read()


def sin_alcance():
    """Every by-id fetch whose own statement says nothing about a tenant."""
    hallados = []
    for rel, texto in fuentes():
        for m in POR_ID.finditer(texto):
            # The statement around the match, not the line: these are
            # routinely written across three or four lines.
            desde = texto.rfind("\n\n", 0, m.start())
            inicio = max(texto.rfind("\n", 0, m.start() - 200), desde, 0)
            fin = texto.find(".first()", m.end())
            fin = fin + 8 if 0 < fin < m.end() + 300 else m.end() + 200
            sentencia = texto[inicio:fin]
            if ALCANCE.search(sentencia):
                continue
            linea = texto.count("\n", 0, m.start()) + 1
            hallados.append("%s:%d  models.%s.id ==" % (rel, linea, m.group(1)))
    return hallados


class NoRowIsFetchedByIdAlone(unittest.TestCase):

    def test_no_unscoped_fetch_by_id(self):
        hallados = sin_alcance()
        self.assertEqual(
            hallados, [],
            "fetched by id with no tenant scope - use get_scoped(db, model, "
            "id, org_ids):\n  " + "\n  ".join(hallados))

    def test_the_alarm_itself_detects_one(self):
        """A check that cannot fail is not a check. The shape it looks for,
        written out, has to be caught."""
        suelta = ('db_team = db.query(models.Team)'
                  '.filter(models.Team.id == int(team_id)).first()')
        self.assertRegex(suelta, POR_ID)
        self.assertNotRegex(suelta, ALCANCE)

    def test_a_scoped_fetch_is_not_flagged(self):
        correcta = "db_team = get_scoped(db, models.Team, int(team_id), org_ids)"
        self.assertRegex(correcta, ALCANCE)


if __name__ == "__main__":
    unittest.main(verbosity=2)
