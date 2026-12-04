"""
Kumü — record who put each price in the row
===========================================

    source ~/.kumu_env
    python3 pipeline/migrate_price_source.py            # muestra qué haría
    python3 pipeline/migrate_price_source.py --i-mean-it

Adds `players.market_value_source` and fills it only where the provenance
can be proven from the row itself.

WHY
---
Two writers put a number in `players.market_value`, and until now neither
left a mark. `pipeline/load.py` derives it from the performance index - a
declared estimate, a product feature. `ingest_service.py` writes whatever
price the client's own record carried - a measurement. Both landed in the
same bare Float, and both UPSERTs said `market_value = EXCLUDED.market_value`.

So the pipeline overwrote client prices on every run, in silence, and the
report had no way to tell which kind of number it was pricing a transfer
on. `_declared_price` in the generator was written for this column and has
been returning False for every row since, correctly, because the column did
not exist.

WHAT CAN BE PROVEN, AND WHAT CANNOT
-----------------------------------
`estimate_market_value` is a pure function of the performance index, and
the index is stored. So for any row we can recompute what the pipeline
WOULD have written and compare:

  - it matches     -> the pipeline wrote it. Stamp 'kumu_estimate'.
  - it does not    -> somebody else wrote it, or the index changed after the
                      price was written. Either way this row cannot say
                      which. Leave NULL.

NULL means unknown provenance, and it is a different claim from
'kumu_estimate'. Writing the likelier of the two over a row that cannot
prove it is exactly what this column exists to prevent. From here on both
writers stamp their own mark, so only what is already loaded can stay NULL.
"""

import argparse
import json
import os
import sys

from sqlalchemy import create_engine, text

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pricing import estimate_market_value  # noqa: E402

ADD = ("ALTER TABLE players "
       "ADD COLUMN IF NOT EXISTS market_value_source VARCHAR")
INDEX = ("CREATE INDEX IF NOT EXISTS ix_players_market_value_source "
         "ON players (market_value_source)")
READ = ("SELECT id, market_value, performance_index FROM players "
        "ORDER BY id")
FILL = ("UPDATE players SET market_value_source = 'kumu_estimate' "
        "WHERE id = ANY(:ids) AND market_value_source IS NULL")


def _index(raw):
    """The stored index, whichever shape the driver hands back."""
    if isinstance(raw, str):
        try:
            return json.loads(raw)
        except ValueError:
            return None
    return raw


def clasificar(filas):
    """Split the rows by what their own price can prove."""
    reproducibles, ajenas, sin_precio = [], [], []
    for fila in filas:
        pid, precio, indice = fila[0], fila[1], _index(fila[2])
        if precio is None or float(precio) <= 0:
            sin_precio.append(pid)
            continue
        esperado = estimate_market_value(indice)
        # The stored figure is already rounded to the euro by the same
        # function, so a cent of tolerance is slack, not a fudge factor.
        if abs(float(precio) - float(esperado)) < 1.0:
            reproducibles.append(pid)
        else:
            ajenas.append((pid, float(precio), float(esperado)))
    return reproducibles, ajenas, sin_precio


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--i-mean-it", action="store_true")
    args = parser.parse_args()

    url = os.environ.get("DATABASE_URL")
    if not url:
        print("Falta DATABASE_URL. Corre `source ~/.kumu_env` primero.",
              file=sys.stderr)
        return 1

    engine = create_engine(url)

    with engine.connect() as conn:
        existe = conn.execute(text(
            "SELECT 1 FROM information_schema.columns "
            "WHERE table_name = 'players' "
            "AND column_name = 'market_value_source'")).scalar()
        filas = conn.execute(text(READ)).fetchall()

    reproducibles, ajenas, sin_precio = clasificar(filas)

    print()
    print("  columna market_value_source: %s"
          % ("ya existe" if existe else "no existe todavía"))
    print("  %d jugadores en la tabla" % len(filas))
    print()
    print("  %4d con precio que reproduce estimate_market_value  -> 'kumu_estimate'"
          % len(reproducibles))
    print("  %4d con precio que NO lo reproduce                  -> NULL (origen desconocido)"
          % len(ajenas))
    print("  %4d sin precio                                      -> NULL (nada que marcar)"
          % len(sin_precio))
    print()

    if ajenas:
        print("  Las que no reproducen la fórmula, primeras 10:")
        print("    %-6s %14s %14s" % ("id", "en la tabla", "la fórmula daría"))
        for pid, precio, esperado in ajenas[:10]:
            print("    %-6s %14.0f %14.0f" % (pid, precio, esperado))
        if len(ajenas) > 10:
            print("    ... y %d más" % (len(ajenas) - 10))
        print()
        print("  Pueden ser precios de cliente, o filas cuyo índice cambió")
        print("  después de que se escribió el precio. La fila no puede decir")
        print("  cuál, así que quedan en NULL.")
        print()

    if not args.i_mean_it:
        print("Lo que haría:")
        print("  ALTER TABLE players ADD COLUMN market_value_source VARCHAR")
        print("  CREATE INDEX ix_players_market_value_source")
        print("  UPDATE %d filas SET market_value_source = 'kumu_estimate'"
              % len(reproducibles))
        print()
        print("  Nada se sobrescribe: el UPDATE sólo toca filas en NULL.")
        print()
        print("Para aplicarlo:")
        print("  python3 pipeline/migrate_price_source.py --i-mean-it")
        print()
        return 0

    with engine.begin() as conn:
        conn.execute(text(ADD))
        conn.execute(text(INDEX))
        escritas = 0
        if reproducibles:
            res = conn.execute(text(FILL), {"ids": reproducibles})
            escritas = res.rowcount or 0

    with engine.connect() as conn:
        resumen = conn.execute(text(
            "SELECT COALESCE(market_value_source, '(NULL)') AS origen, "
            "COUNT(*) FROM players GROUP BY 1 ORDER BY 2 DESC")).fetchall()

    print("Hecho.")
    print("  %d filas marcadas 'kumu_estimate'" % escritas)
    print()
    print("  Cómo quedó la tabla:")
    for origen, n in resumen:
        print("    %-16s %d" % (origen, n))
    print()
    print("  Desde ahora el pipeline estampa 'kumu_estimate' y la ingesta")
    print("  'client', así que sólo lo ya cargado puede quedar en NULL.")
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
