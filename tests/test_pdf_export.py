"""
Kumü — the PDF opens for every report, and argues with its own verdict
=======================================================================

    python3 tests/test_pdf_export.py

Three things the redesign has to keep true. The export is the artefact that
leaves the building, so a stored report of any age has to open. The verdict is
read from the fit score alone, so the page has to say when the same report's
other figures disagree with it. And the download has to work for a player
whose name is not plain ASCII: the header is latin-1, and "Modrić" went into
it raw, which answered 500 with no file.
"""
import os
import sys
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "backend"))
os.environ.setdefault("DATABASE_URL", "sqlite://")

from app.services.pdf_generator import PDFReportGenerator, human_date, money  # noqa: E402
from app.services.scouting_report_generator import ScoutingReportGenerator  # noqa: E402
from test_absences import CLUB, player  # noqa: E402

INDEX = {"value": 72.4, "raw_value": 72.4, "trend": 0.1,
         "volatility": 0.08, "confidence": 0.92, "scaled": True}


def pdf(report):
    return PDFReportGenerator().generate_pdf(report).getvalue()


class AnyStoredReportOpens(unittest.TestCase):

    def test_an_empty_report(self):
        self.assertTrue(pdf({}).startswith(b"%PDF"))

    def test_sections_present_and_null(self):
        self.assertTrue(pdf({k: None for k in ScoutingReportGenerator.SECTIONS}).startswith(b"%PDF"))

    def test_a_real_one_with_and_without_an_index(self):
        g = ScoutingReportGenerator()
        for overrides in ({}, {"performance_index": INDEX, "match_score": 78.0},
                          {"age": None, "performance_history": []},
                          {"name": "Ş. <b>Ünlü</b> & Łukasz " * 6, "performance_index": INDEX}):
            with self.subTest(overrides=list(overrides)):
                self.assertTrue(pdf(g.generate_full_report(player(**overrides), CLUB)).startswith(b"%PDF"))


class ThePageArguesWithItsVerdict(unittest.TestCase):

    REPORT = {
        "executive_summary": {"recommendation": "RECOMMENDED", "match_score": 77.6, "overall_percentile": 10},
        "comparison_analysis": {"squad_comparison": {"performance_improvement_pct": -16.9, "basis": "vs typical CBs"}},
        "tactical_analysis": {"style_compatibility": {"compatibility_score": 23.4}},
    }

    def test_every_contrary_figure_is_named(self):
        said = " ".join(PDFReportGenerator()._against(self.REPORT))
        for figure in ("10th percentile", "16.9% below", "23.4 of 100"):
            self.assertIn(figure, said)

    def test_nothing_is_invented_when_figures_are_absent(self):
        self.assertEqual(PDFReportGenerator()._against({}), [])
        self.assertEqual(PDFReportGenerator()._supports({}), [])


class SmallThingsAReaderSees(unittest.TestCase):

    def test_the_date_is_written_for_a_person(self):
        self.assertEqual(human_date("2026-12-30T18:01:34.738011"), "30 December 2026")

    def test_a_fee_reads_as_it_does_on_screen(self):
        self.assertEqual([money(v) for v in (698_800, 103_080_988, None, 0)],
                         ["€699K", "€103.1M", "n/a", "n/a"])

    def test_the_download_header_survives_any_name(self):
        from app.api.v1.endpoints.reports import _pdf_disposition
        h = _pdf_disposition({"report_metadata": {"player_name": 'Luka Modrić "x"\r\n'}}, 7)
        h.encode("latin-1")
        self.assertNotIn("\n", h)
        self.assertIn("filename*=UTF-8''scouting_report_Luka_Modri%C4%87", h)


if __name__ == "__main__":
    unittest.main(verbosity=2)
