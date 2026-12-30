"""
Kumü — the PDF carries the same caveat the screen does
=======================================================

    python3 tests/test_pdf_basis.py

The match score drops a component it could not measure and renormalises
the weight over the rest. `_match_basis` names what is missing, and the
on-screen report prints it under the figure. The PDF printed the figure
and left the caveat out, so a score measured on half its components looked
the same on paper as one measured on all four - and the PDF is the artefact
that leaves the building, in an email to a sporting director.

Silent at full coverage, exactly as the generator leaves it: a caveat that
is always there is decoration.
"""
import os
import sys
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "backend"))

from app.services.pdf_generator import PDFReportGenerator  # noqa: E402

BASE = {
    "recommendation": "RECOMMENDED",
    "action": "Proceed with negotiations",
    "match_score": 78.0,
    "overall_percentile": 60,
    "executive_statement": "A statement.",
    "key_findings": [],
}

BASIS = ("Measured on 75% of what makes up this figure: nothing here could "
         "score development, so it left the average rather than entering it "
         "as a guess.")


def textos(elements):
    """Rendered text from Paragraphs and from the cells of Tables - the
    match score lives in a summary Table, not a Paragraph, so a helper that
    reads only Paragraph.text cannot see it."""
    out = []
    for e in elements:
        if isinstance(e, str):
            out.append(e)
        if hasattr(e, "text"):
            out.append(e.text)
        # The score is drawn on a scale inside a two-column table, so cells
        # hold lists of elements as often as they hold one.
        for fila in getattr(e, "_cellvalues", []) or []:
            for celda in fila:
                out.extend(textos(celda if isinstance(celda, (list, tuple)) else [celda]))
    return [x for x in out if isinstance(x, str)]


class ThePdfPrintsTheMatchBasis(unittest.TestCase):

    def setUp(self):
        self.g = PDFReportGenerator()

    def test_the_basis_appears_when_present(self):
        t = textos(self.g._generate_executive_summary({**BASE, "match_basis": BASIS}))
        self.assertTrue(any("Measured on 75%" in x for x in t),
                        "the match basis was not rendered in the PDF")

    def test_nothing_is_added_at_full_coverage(self):
        """match_basis is None when every component was read. The PDF must
        then say nothing, not print an empty note."""
        t = textos(self.g._generate_executive_summary({**BASE, "match_basis": None}))
        self.assertFalse(any("Measured on" in x for x in t), str(t))

    def test_an_older_report_without_the_key_does_not_break(self):
        t = textos(self.g._generate_executive_summary(dict(BASE)))
        self.assertFalse(any("Measured on" in x for x in t), str(t))
        # and the score itself still prints
        self.assertTrue(any("78.0%" in x for x in t), str(t))


if __name__ == "__main__":
    unittest.main(verbosity=2)
