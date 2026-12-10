# Kumu 2.0 — Metric provenance

Every analytical metric Kumu computes declares where its definition came from —
the same principle the product applies to data ("every figure declares its
origin") turned on the methods themselves. The source of record for metric
definitions is **football-docs** (docs.football, v0.17.14), queried in development
through its MCP `get_metric` / `list_metrics` tools.

When you implement or change a metric, add a row here: the formula you
implemented, the football-docs metric card it came from, the date you checked it,
and where it lives in the code. **A metric with no row is a metric with no
declared origin — treat that as a defect.**

| Metric | Formula (as implemented) | Source (football-docs metric card) | Checked | Implemented in |
|--------|--------------------------|------------------------------------|---------|----------------|
| _xG (example)_ | _fill from `get_metric xG`_ | _card id + cited source_ | _YYYY-MM-DD_ | _path_ |

## How to fill a row
In a Claude Code session in this repo (football-docs MCP is wired):
1. `get_metric <name>` → returns the published formula, its source, and a checked quote.
2. Implement it, keeping the formula faithful to the card.
3. Record here: the formula as implemented, the card's cited source, today's date,
   and the code path.
4. Re-check periodically; football-docs is versioned — note the version you used.
