"""PDF generation service for scouting reports."""
from app.services.scouting_report_generator import ordinal
from io import BytesIO
from typing import Dict, Any
from reportlab.graphics.shapes import Drawing, Line, Rect, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter, A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    PageBreak,
    KeepTogether,
)
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from datetime import datetime


class PDFReportGenerator:
    """Generate PDF reports from scouting report data."""

    def __init__(self):
        self.styles = getSampleStyleSheet()
        self._setup_custom_styles()

    # Same palette as the interface. A report that is printed and taken into a
    # meeting is the product's most important artefact, so it should not look
    # like a different product from the screen it came from.
    INK = colors.HexColor("#0F2E22")
    INK_SOFT = colors.HexColor("#3D5A4C")
    INK_FAINT = colors.HexColor("#7C9387")
    FIELD = colors.HexColor("#1A7A4C")
    FIELD_WASH = colors.HexColor("#E8F2EC")
    RULE = colors.HexColor("#DCE4DF")
    PAPER_SUNK = colors.HexColor("#F3F6F4")
    FLAG = colors.HexColor("#9A5B0B")
    FLAG_WASH = colors.HexColor("#FDF6EC")

    def _setup_custom_styles(self):
        """Set up custom paragraph styles."""
        # Title style
        self.styles.add(
            ParagraphStyle(
                name="CustomTitle",
                parent=self.styles["Heading1"],
                fontSize=24,
                textColor=colors.HexColor("#1a1a1a"),
                spaceAfter=30,
                alignment=TA_CENTER,
                fontName="Helvetica-Bold",
            )
        )

        # Section header style
        self.styles.add(
            ParagraphStyle(
                name="SectionHeader",
                parent=self.styles["Heading2"],
                fontSize=16,
                textColor=colors.HexColor("#2c3e50"),
                spaceAfter=12,
                spaceBefore=12,
                fontName="Helvetica-Bold",
                borderWidth=1,
                borderColor=colors.HexColor("#3498db"),
                borderPadding=5,
                backColor=colors.HexColor("#ecf0f1"),
            )
        )

        # Subsection style
        self.styles.add(
            ParagraphStyle(
                name="SubSection",
                parent=self.styles["Heading3"],
                fontSize=12,
                textColor=self.INK_SOFT,
                spaceAfter=8,
                fontName="Helvetica-Bold",
            )
        )

        # A page opener, so each vertex of the analysis starts somewhere.
        self.styles.add(
            ParagraphStyle(
                name="PageTitle",
                parent=self.styles["Heading1"],
                fontSize=22,
                leading=26,
                textColor=self.INK,
                spaceAfter=4,
                fontName="Times-Roman",
            )
        )

        self.styles.add(
            ParagraphStyle(
                name="Standfirst",
                parent=self.styles["Normal"],
                fontSize=10.5,
                leading=15,
                textColor=self.INK_SOFT,
                spaceAfter=16,
                fontName="Helvetica",
            )
        )

        # What a number means and how it was produced. The reader of this
        # report has to defend its conclusions to someone else, and a figure
        # he cannot explain is a figure he cannot use.
        self.styles.add(
            ParagraphStyle(
                name="Explain",
                parent=self.styles["Normal"],
                fontSize=9,
                leading=13,
                textColor=self.INK_SOFT,
                fontName="Helvetica",
            )
        )

        self.styles.add(
            ParagraphStyle(
                name="Caveat",
                parent=self.styles["Normal"],
                fontSize=9,
                leading=13,
                textColor=self.FLAG,
                fontName="Helvetica",
            )
        )

        self.styles.add(
            ParagraphStyle(
                name="BigFigure",
                parent=self.styles["Normal"],
                fontSize=34,
                leading=36,
                textColor=self.INK,
                fontName="Times-Roman",
            )
        )

        self.styles.add(
            ParagraphStyle(
                name="FigureLabel",
                parent=self.styles["Normal"],
                fontSize=8.5,
                textColor=self.INK_FAINT,
                fontName="Helvetica",
                spaceBefore=2,
            )
        )

    # ---------------------------------------------------------------- pieces
    #
    # The report used to be three pages of prose and tables. A sporting
    # director reading it had the conclusions but not the reasoning, so every
    # figure had to be taken on trust — which is the opposite of what Kumü
    # claims to offer. These pieces exist so each number arrives with its
    # meaning, its method and its limits attached.

    def _explain(self, what: str, how: str, caveat: str = None) -> list:
        """A box that says what a figure means and how it was produced."""
        filas = [
            [Paragraph(f"<b>What this is.</b> {what}", self.styles["Explain"])],
            [Paragraph(f"<b>How it is produced.</b> {how}", self.styles["Explain"])],
        ]
        if caveat:
            filas.append([Paragraph(f"<b>Read with care.</b> {caveat}",
                                    self.styles["Caveat"])])
        t = Table(filas, colWidths=[6.3 * inch])
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), self.PAPER_SUNK),
            ("LINEBEFORE", (0, 0), (0, -1), 2, self.FIELD),
            ("LEFTPADDING", (0, 0), (-1, -1), 10),
            ("RIGHTPADDING", (0, 0), (-1, -1), 10),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]))
        return [Spacer(1, 8), t, Spacer(1, 14)]

    def _figure_row(self, items: list) -> Table:
        """Two or three headline numbers across the page, each with a label."""
        celdas, anchos = [], []
        for valor, etiqueta in items:
            celdas.append([
                Paragraph(str(valor), self.styles["BigFigure"]),
                Paragraph(etiqueta, self.styles["FigureLabel"]),
            ])
            anchos.append(6.3 * inch / len(items))
        t = Table([[Table([[c[0]], [c[1]]]) for c in celdas]], colWidths=anchos)
        t.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ("TOPPADDING", (0, 0), (-1, -1), 0),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 12),
        ]))
        return t

    def _percentile_bars(self, pares: list) -> Drawing:
        """Percentiles as bars against the same baseline.

        A column of '73rd percentile' strings is accurate and unreadable; the
        point of a percentile is the comparison, so it should be seen at once.
        """
        pares = [(n, v) for n, v in pares if isinstance(v, (int, float))][:8]
        if not pares:
            return None

        fila = 17
        d = Drawing(440, len(pares) * fila + 18)
        ancho_barra = 250
        x0 = 150

        # Reference lines at the quartiles, so a bar means something.
        for marca in (25, 50, 75):
            x = x0 + ancho_barra * marca / 100
            d.add(Line(x, 10, x, len(pares) * fila + 10,
                       strokeColor=self.RULE, strokeWidth=0.5))
            d.add(String(x - 6, 2, f"p{marca}", fontSize=6,
                         fillColor=self.INK_FAINT))

        for i, (nombre, valor) in enumerate(reversed(pares)):
            y = 14 + i * fila
            d.add(String(0, y, nombre[:26], fontSize=8, fillColor=self.INK_SOFT))
            largo = max(2, ancho_barra * float(valor) / 100)
            d.add(Rect(x0, y - 2, largo, 9,
                       fillColor=self.FIELD if valor >= 50 else self.INK_FAINT,
                       strokeColor=None))
            d.add(String(x0 + largo + 5, y, f"{int(valor)}", fontSize=8,
                         fillColor=self.INK_SOFT))
        return d

    def _pitch(self, perfil: Dict[str, Any]) -> Drawing:
        """The player's zone map, drawn from the stored spatial profile."""
        if not perfil:
            return None
        zonas = perfil.get("touch_zones") or {}
        flujos = perfil.get("pass_flows") or {}
        if not zonas and not flujos:
            return None

        grid = perfil.get("grid") or {}
        cols, rows = grid.get("cols", 6), grid.get("rows", 4)
        W, H = 420.0, 280.0
        cw, ch = W / cols, H / rows
        d = Drawing(W, H + 6)

        d.add(Rect(0, 0, W, H, fillColor=colors.white,
                   strokeColor=self.RULE, strokeWidth=1))

        maximo = max(zonas.values()) if zonas else 1
        for z, n in zonas.items():
            z = int(z)
            x, y = (z % cols) * cw, H - (z // cols + 1) * ch
            intensidad = 0.08 + 0.55 * (n / maximo)
            d.add(Rect(x, y, cw, ch, strokeColor=None,
                       fillColor=colors.Color(0.102, 0.478, 0.298, alpha=intensidad)))

        for i in range(1, cols):
            d.add(Line(i * cw, 0, i * cw, H, strokeColor=self.RULE, strokeWidth=0.4))
        for i in range(1, rows):
            d.add(Line(0, i * ch, W, i * ch, strokeColor=self.RULE, strokeWidth=0.4))
        d.add(Line(W / 2, 0, W / 2, H, strokeColor=self.RULE.clone(), strokeWidth=0.8))

        # The strongest passing links, so the shape of his game is visible.
        fuertes = sorted(flujos.items(), key=lambda kv: -kv[1])[:10]
        if fuertes:
            tope = fuertes[0][1]
            for clave, n in fuertes:
                a, b = (int(x) for x in clave.split("-"))
                if a == b:
                    continue
                ax = (a % cols + 0.5) * cw
                ay = H - (a // cols + 0.5) * ch
                bx = (b % cols + 0.5) * cw
                by = H - (b // cols + 0.5) * ch
                d.add(Line(ax, ay, bx, by, strokeColor=self.FIELD,
                           strokeWidth=0.4 + 1.6 * n / tope))
        return d

    def _percentiles_from(self, report_data: Dict[str, Any]) -> list:
        """Pull whatever percentiles the report carries, in a stable order.

        The per-metric percentiles live under position_specific_analysis -
        one block per category, each metric a dict carrying its "percentile".
        This used to look only for percentile_rankings / percentiles /
        metric_percentiles, none of which the generator produces, so the
        chart always fell through to the single Overall bar at the bottom: a
        percentile chart with one bar. A metric with no benchmark carries a
        None percentile and is left out rather than drawn at zero.
        """
        stats = report_data.get("statistical_overview") or {}
        salida = []
        psa = stats.get("position_specific_analysis")
        if isinstance(psa, dict):
            for metrics in psa.values():
                if not isinstance(metrics, dict):
                    continue
                for nombre, info in metrics.items():
                    v = info.get("percentile") if isinstance(info, dict) else None
                    if isinstance(v, (int, float)):
                        salida.append((nombre.replace("_", " ").capitalize(), v))
        # Older reports, still opened by GET /{id}, carried a flat block.
        if not salida:
            for clave in ("percentile_rankings", "percentiles", "metric_percentiles"):
                bloque = stats.get(clave)
                if isinstance(bloque, dict):
                    for nombre, valor in bloque.items():
                        v = valor.get("percentile") if isinstance(valor, dict) else valor
                        if isinstance(v, (int, float)):
                            salida.append((nombre.replace("_", " ").capitalize(), v))
                    break
        # Last resort: a single Overall bar from the league comparison.
        comp = (report_data.get("comparison_analysis") or {}).get("league_comparison") or {}
        if not salida and isinstance(comp.get("league_percentile"), (int, float)):
            salida.append(("Overall", comp["league_percentile"]))
        return salida

    def _market_explanation(self, market: Dict[str, Any]) -> list:
        """Say which market each side of the valuation was measured on.

        A return computed across two markets is expected to look large — that
        gap is the opportunity being described — so the reader has to see that
        two scales were involved, and whether either was measured or assumed.
        """
        # Its own key now. Reports stored before that move carry it inside
        # roi_analysis, and those rows are still opened by GET /{id}, so the
        # old home is read as a fallback rather than dropped.
        roi = market.get("roi_analysis") or {}
        base = market.get("market_basis") or roi.get("market_basis") or {}
        vende = (base.get("fee_market") or "unknown").replace("_", " ")
        compra = (base.get("value_market") or "unknown").replace("_", " ")
        proy = base.get("projected_index") or {}

        caveat = None
        if base.get("cross_market"):
            caveat = (
                f"This is a move between markets, so the return is large by "
                f"construction: the fee is priced in {vende} and the value they "
                f"produce in {compra}. "
            )
            if proy.get("adjusted") and proy.get("value") is not None:
                caveat += (
                    f"The index is projected from {proy.get('factor')}× the "
                    f"league-strength ratio to {proy['value']} at the buyer, "
                    f"because a rating earned against weaker opposition is worth "
                    f"less against stronger."
                )
        fuentes = [base.get("fee_anchor_source"), base.get("value_anchor_source")]
        if "curated" in fuentes:
            caveat = (caveat or "") + (
                " At least one market anchor is still declared curation rather "
                "than measurement, and will be replaced once enough observed "
                "values exist for that league."
            )

        return self._explain(
            "What the player costs, what they are worth to this club, and the "
            "return over the contract.",
            f"The fee is priced on the scale of the market they leave ({vende}); "
            f"the value they generate on the scale of the market they join "
            f"({compra}), counting only what they add above a replacement-level "
            f"player a club could sign cheaply.",
            caveat,
        )

    def _generate_method(self, report_data: Dict[str, Any]) -> list:
        """Closing page: what was measured, what was estimated, what was decided.

        Kumü's claim is not that its numbers are better than anyone else's. It
        is that each one states where it came from, so a reader can weigh it
        rather than trust it. That claim is worth a page.
        """
        e = [Paragraph("Method and limits", self.styles["PageTitle"])]
        e.append(Paragraph(
            "Every figure in this report is one of three things. None of them "
            "is hidden.", self.styles["Standfirst"]))

        filas = [
            [Paragraph("<b>Measured</b>", self.styles["Explain"]),
             Paragraph(
                 "Computed from match events: per-90 rates, match ratings, the "
                 "performance index and every percentile. The index is normalised "
                 "within each position, so a centre-back and a striker are "
                 "comparable.", self.styles["Explain"])],
            [Paragraph("<b>Estimated</b>", self.styles["Explain"]),
             Paragraph(
                 "Derived by Kumü where the source carries nothing: market value "
                 "when the club supplies none, and any figure built on it, "
                 "including the return. Age is absent from this source, so no "
                 "age-dependent judgement is made at all.",
                 self.styles["Explain"])],
            [Paragraph("<b>Decided</b>", self.styles["Explain"]),
             Paragraph(
                 "Judgements declared in advance: club playing styles, the level "
                 "each club operates at, league strength, and what a point of "
                 "performance is worth in each market. These are replaced by "
                 "measurement as licensed data arrives.", self.styles["Explain"])],
        ]
        t = Table(filas, colWidths=[1.1 * inch, 5.2 * inch])
        t.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LINEBELOW", (0, 0), (-1, -2), 0.5, self.RULE),
            ("TOPPADDING", (0, 0), (-1, -1), 8),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ]))
        e.append(t)

        e.append(Spacer(1, 18))
        e.append(Paragraph("What this report cannot tell you",
                           self.styles["SubSection"]))
        for linea in (
            "Whether a high compatibility score predicts a successful signing. "
            "The engine has not been tested against completed transfers, and "
            "saying so is more useful than implying otherwise.",
            "How the player performs in roles the source does not record. Aerial "
            "duels and blocks are absent from this data, so roles built on them "
            "score low for everyone — a gap in the data, not in the player.",
            "What a club actually pays. No observed transfer fee enters any "
            "calculation here.",
        ):
            e.append(Paragraph(f"• {linea}", self.styles["Explain"]))
            e.append(Spacer(1, 5))

        meta = report_data.get("report_metadata") or {}
        e.append(Spacer(1, 20))
        e.append(Paragraph(
            f"Kumü · generated {str(meta.get('generated_date', ''))[:10]}",
            self.styles["FigureLabel"]))
        return e

    def generate_pdf(self, report_data: Dict[str, Any]) -> BytesIO:
        """
        Generate a PDF from scouting report data.

        Args:
            report_data: The scouting report data dictionary

        Returns:
            BytesIO: PDF file as bytes
        """
        buffer = BytesIO()
        doc = SimpleDocTemplate(
            buffer,
            pagesize=A4,
            rightMargin=72,
            leftMargin=72,
            topMargin=72,
            bottomMargin=72,
        )

        # Container for the 'Flowable' objects
        elements = []

        # One vertex of the analysis per page, each opening with what the
        # figures on it mean. Three dense pages left the reader with
        # conclusions and no way to check them.
        elements.extend(self._generate_title(report_data.get("report_metadata", {})))

        if "executive_summary" in report_data:
            elements.extend(self._generate_executive_summary(report_data["executive_summary"]))
            elements.extend(self._explain(
                "A single compatibility figure and where the player ranks against "
                "others in the same position.",
                "Four components, weighted: how they perform in the role, whether "
                "the club needs that position and suits their style, how far the fee "
                "stretches the budget, and how much room they have to develop there.",
                "Compatibility is a judgement about fit, not a prediction of "
                "success. Kumü has not yet been validated against completed "
                "transfers.",
            ))

        if "statistical_overview" in report_data:
            elements.append(PageBreak())
            elements.extend(self._generate_statistical_overview(
                report_data["statistical_overview"]))
            barras = self._percentile_bars(self._percentiles_from(report_data))
            if barras:
                elements.append(Spacer(1, 10))
                elements.append(barras)
            elements.extend(self._explain(
                "Where this player sits against others in the same position.",
                "Every metric is a per-90 rate computed from match events, then "
                "ranked against players in the same position in the reference "
                "population. The 50th percentile is the typical player for that "
                "role.",
            ))

        if "tactical_analysis" in report_data:
            elements.append(PageBreak())
            elements.extend(self._generate_tactical_analysis(
                report_data["tactical_analysis"]))
            base = (report_data["tactical_analysis"] or {}).get("style_basis") or {}
            medido = base.get("measured_territory")
            elements.extend(self._explain(
                "Whether the club needs this position, and whether their game suits "
                "how they play.",
                "Need is read from the club's actual squad — how many players it "
                "has in the position and how good they are. Style compares their "
                "output to the club's declared possession and pressing profile.",
                (f"The club's style used in the score is declared curation. Measured "
                 f"from its squad's passing, territory reads {medido}; it is shown "
                 f"for reference and not used, because territory over one tournament "
                 f"reflects game state as much as intent.") if medido is not None else None,
            ))

        if "physical_profile" in report_data:
            elements.append(PageBreak())
            elements.extend(self._generate_physical_profile(report_data["physical_profile"]))
            cancha = self._pitch(report_data.get("spatial_profile"))
            if cancha:
                elements.append(Paragraph("Where they play", self.styles["SubSection"]))
                elements.append(cancha)
                elements.extend(self._explain(
                    "The zones they are involved in, and the passing links they repeat.",
                    "Shading is how often they touched the ball in each zone; lines "
                    "are their most frequent completed passes between zones. Failed "
                    "passes are excluded, because their destination is where the "
                    "ball was cut off rather than where it was aimed.",
                ))

        if "market_analysis" in report_data:
            elements.append(PageBreak())
            elements.extend(self._generate_market_analysis(report_data["market_analysis"]))
            elements.extend(self._market_explanation(report_data["market_analysis"]))

        if "comparison_analysis" in report_data:
            elements.append(PageBreak())
            elements.extend(self._generate_comparison_analysis(
                report_data["comparison_analysis"]))
            elements.extend(self._explain(
                "How they measure against the players the club already has, and "
                "against their positional peers.",
                "Squad comparison uses the destination club's real squad where one "
                "is on file. Where it is not, the comparison falls back to players "
                "around the positional median and says so.",
            ))

        if "risk_assessment" in report_data:
            elements.append(PageBreak())
            elements.extend(self._generate_risk_assessment(report_data["risk_assessment"]))

        if "negotiation_strategy" in report_data:
            elements.extend(self._generate_negotiation_strategy(
                report_data["negotiation_strategy"]))

        elements.append(PageBreak())
        elements.extend(self._generate_method(report_data))

        # Build PDF
        doc.build(elements)
        buffer.seek(0)
        return buffer

    def _generate_title(self, metadata: Dict[str, Any]) -> list:
        """Generate title page elements."""
        elements = []

        # Main title
        title_text = f"Scouting Report"
        elements.append(Paragraph(title_text, self.styles["CustomTitle"]))
        elements.append(Spacer(1, 0.2 * inch))

        # Player and team info
        player_name = metadata.get("player_name", "Unknown Player")
        team_name = metadata.get("team_name", "Unknown Team")
        generated_date = metadata.get("generated_date", datetime.now().strftime("%Y-%m-%d"))

        info_data = [
            ["Player:", player_name],
            ["Team:", team_name],
            ["Generated:", generated_date],
        ]

        info_table = Table(info_data, colWidths=[2 * inch, 4 * inch])
        info_table.setStyle(
            TableStyle(
                [
                    ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                    ("FONTNAME", (1, 0), (1, -1), "Helvetica"),
                    ("FONTSIZE", (0, 0), (-1, -1), 12),
                    ("ALIGN", (0, 0), (-1, -1), "LEFT"),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        elements.append(info_table)
        elements.append(Spacer(1, 0.5 * inch))

        return elements

    def _generate_executive_summary(self, data: Dict[str, Any]) -> list:
        """Generate executive summary section."""
        elements = []

        elements.append(Paragraph("Executive Summary", self.styles["SectionHeader"]))

        # Recommendation and action
        recommendation = data.get("recommendation", "N/A")
        action = data.get("action", "N/A")
        match_score = data.get("match_score")
        # None, not 0, when no population could place the player. `.get` with
        # a default does not cover it: the key is present and holds None, and
        # ordinal(None) would print a percentile for a ranking that was never
        # made.
        percentile = data.get("overall_percentile")

        summary_data = [
            ["Recommendation:", recommendation],
            ["Action:", action],
            ["Match Score:", f"{match_score:.1f}%"
             if isinstance(match_score, (int, float)) else "n/a"],
            ["Overall Percentile:",
             ordinal(percentile) if isinstance(percentile, (int, float))
             else "not established"],
        ]

        summary_table = Table(summary_data, colWidths=[2 * inch, 4 * inch])
        summary_table.setStyle(
            TableStyle(
                [
                    ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                    ("FONTNAME", (1, 0), (1, -1), "Helvetica"),
                    ("FONTSIZE", (0, 0), (-1, -1), 11),
                    ("ALIGN", (0, 0), (0, -1), "LEFT"),
                    ("ALIGN", (1, 0), (1, -1), "LEFT"),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                    ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f8f9fa")),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                    ("TOPPADDING", (0, 0), (-1, -1), 8),
                ]
            )
        )
        elements.append(summary_table)

        # How much of the match score could be read, when it was less than
        # all of it. The on-screen report prints this under the figure; the
        # PDF left it out, so a figure measured on half its components looked
        # the same on paper as one measured on all four. Silent at full
        # coverage, exactly as the generator leaves it.
        match_basis = data.get("match_basis")
        if match_basis:
            elements.append(Paragraph(match_basis, self.styles["Caveat"]))

        elements.append(Spacer(1, 0.2 * inch))

        # Executive statement
        statement = data.get("executive_statement", "")
        if statement:
            elements.append(Paragraph("<b>Executive Statement:</b>", self.styles["SubSection"]))
            elements.append(Paragraph(statement, self.styles["BodyText"]))
            elements.append(Spacer(1, 0.1 * inch))

        # Key findings
        key_findings = data.get("key_findings", [])
        if key_findings:
            elements.append(Paragraph("<b>Key Findings:</b>", self.styles["SubSection"]))
            for finding in key_findings:
                # Findings carry their origin now; older reports are strings.
                if isinstance(finding, dict):
                    origen = finding.get("origin")
                    finding = finding.get("text", "")
                    if origen in ("estimated", "decided"):
                        finding = f"{finding} <i>({origen})</i>"
                elements.append(Paragraph(f"• {finding}", self.styles["BodyText"]))
            elements.append(Spacer(1, 0.3 * inch))

        return elements

    def _generate_statistical_overview(self, data: Dict[str, Any]) -> list:
        """Generate statistical overview section."""
        elements = []

        elements.append(Paragraph("Statistical Overview", self.styles["SectionHeader"]))

        # Statistical strengths
        strengths = data.get("statistical_strengths", [])
        if strengths:
            elements.append(Paragraph("<b>Strengths:</b>", self.styles["SubSection"]))
            for strength in strengths[:5]:  # Limit to top 5
                elements.append(Paragraph(f"• {strength}", self.styles["BodyText"]))
            elements.append(Spacer(1, 0.1 * inch))

        # Statistical weaknesses
        weaknesses = data.get("statistical_weaknesses", [])
        if weaknesses:
            elements.append(Paragraph("<b>Weaknesses:</b>", self.styles["SubSection"]))
            for weakness in weaknesses[:5]:  # Limit to top 5
                elements.append(Paragraph(f"• {weakness}", self.styles["BodyText"]))
            elements.append(Spacer(1, 0.3 * inch))

        return elements

    def _generate_tactical_analysis(self, data: Dict[str, Any]) -> list:
        """Generate tactical analysis section.

        Previously read formation keys the generator never produced
        ("best_fit"/"compatibility_score" instead of "fit"/"score"), and left
        out style fit, role suitability and flexibility entirely, so this
        section printed little more than its heading.
        """
        elements = [Paragraph("Tactical Analysis", self.styles["SectionHeader"])]

        formation = data.get("formation_compatibility", {})
        if formation:
            elements.append(Paragraph("<b>Formation:</b>", self.styles["SubSection"]))
            # No percentage. The generator no longer produces one, because a
            # set-membership test was never a percentage of anything.
            verdict = formation.get("fit")
            elements.append(
                Paragraph(
                    f"{verdict}. {formation.get('note', '')}" if verdict
                    else formation.get("note", "Formation not recorded."),
                    self.styles["BodyText"],
                )
            )
            needs = formation.get("club_needs_position")
            if needs is not None:
                elements.append(
                    Paragraph(
                        "The club declares a need in this position."
                        if needs else
                        "The club does not list this position among its needs.",
                        self.styles["Caveat"],
                    )
                )
            elements.append(Spacer(1, 0.15 * inch))

        style = data.get("style_compatibility", {})
        if style:
            elements.append(Paragraph("<b>Style fit:</b>", self.styles["SubSection"]))
            score = style.get("compatibility_score")
            share = style.get("demand_share")
            if isinstance(score, (int, float)) and not isinstance(score, bool):
                line = f"{score:.1f} out of 100, on the same scale at every club"
                if isinstance(share, (int, float)):
                    line += f" — covering {share * 100:.0f}% of this club's declared style"
                elements.append(Paragraph(line + ".", self.styles["BodyText"]))
            else:
                elements.append(
                    Paragraph(
                        style.get("basis", "Style fit not assessed."),
                        self.styles["BodyText"],
                    )
                )
            trait = style.get("player_style")
            elements.append(
                Paragraph(
                    f"Player trait: {trait}." if trait else "Player trait: not assessed.",
                    self.styles["BodyText"],
                )
            )
            if style.get("player_style_basis"):
                elements.append(
                    Paragraph(style["player_style_basis"], self.styles["Caveat"])
                )
            for note in style.get("notes", [])[:4]:
                elements.append(Paragraph(f"• {note}", self.styles["BodyText"]))
            if style.get("basis") and isinstance(score, (int, float)):
                elements.append(Paragraph(style["basis"], self.styles["Caveat"]))
            elements.append(Spacer(1, 0.15 * inch))

        roles = data.get("role_suitability", {})
        role_scores = roles.get("role_scores", {})
        if role_scores:
            elements.append(Paragraph("<b>Role Suitability:</b>", self.styles["SubSection"]))
            # best_role is None where the measured criteria cannot separate
            # the roles. .get with a default does not catch that - the key is
            # there, holding None - so the page printed "Best role: None".
            mejor = roles.get("best_role")
            elements.append(Paragraph(
                f"Best role: {mejor}" if mejor
                else (roles.get("basis") or "Best role: not assessed"),
                self.styles["BodyText"]))
            for role, detail in role_scores.items():
                if isinstance(detail, dict):
                    # Points over what this source could weigh, not a bare
                    # percentage: criteria resting on a stand-in are left out
                    # of the score, so the denominator moves with the data.
                    evaluables = detail.get("assessable")
                    marca = (
                        f"{detail.get('score', 0)} of {evaluables}"
                        if isinstance(evaluables, (int, float))
                        else f"{detail.get('score', 0)}"
                    )
                    elements.append(
                        Paragraph(f"• {role}: {marca}", self.styles["BodyText"])
                    )
            elements.append(Spacer(1, 0.15 * inch))

        flexibility = data.get("tactical_flexibility", {})
        if flexibility:
            alternatives = ", ".join(flexibility.get("alternative_positions", [])) or "none listed"
            elements.append(
                Paragraph(
                    f"<b>Versatility:</b> {flexibility.get('tactical_flexibility', 'Unknown')}"
                    f" ({flexibility.get('versatility_score', 0)}%) — also covers: {alternatives}",
                    self.styles["BodyText"],
                )
            )
            elements.append(Spacer(1, 0.2 * inch))

        return elements

    def _generate_physical_profile(self, data: Dict[str, Any]) -> list:
        """Generate physical profile section.

        Asked for a "percentile" the generator never emits; it provides
        "score" and "rating", so every attribute printed 0th percentile.
        """
        elements = [Paragraph("Physical Profile", self.styles["SectionHeader"])]

        athletic_scores = data.get("athletic_scores") or {}
        if not athletic_scores:
            # The PDF is the artefact that leaves the building, so a gap here
            # has to read as a gap and not as a section that quietly vanished.
            elements.append(
                Paragraph(
                    data.get("athletic_scores_basis")
                    or "No athletic profile: this source carries no tracking data "
                       "(distance, sprints, speed).",
                    self.styles["Caveat"],
                )
            )
            elements.append(Spacer(1, 0.15 * inch))
        if athletic_scores:
            elements.append(Paragraph("<b>Athletic Attributes:</b>", self.styles["SubSection"]))
            for attr, value in athletic_scores.items():
                if isinstance(value, dict):
                    score = value.get("score")
                    rating = value.get("rating", "")
                    score_text = f"{score:.1f}" if isinstance(score, (int, float)) else "n/a"
                    elements.append(
                        Paragraph(
                            f"• {attr.replace('_', ' ').title()}: {score_text} ({rating})",
                            self.styles["BodyText"],
                        )
                    )
            elements.append(Spacer(1, 0.15 * inch))

        age_analysis = data.get("physical_age_analysis") or {}
        stage = age_analysis.get("development_stage")
        peak = age_analysis.get("peak_years_remaining")
        if stage:
            line = f"<b>Development stage:</b> {stage}"
            # Printed ".get('peak_years_remaining', 0)", so a player with no
            # age came out as "0 peak years remaining" — a verdict, not a gap.
            if isinstance(peak, (int, float)):
                line += f" — {peak} peak years remaining"
            elements.append(Paragraph(line, self.styles["BodyText"]))
        elif age_analysis:
            elements.append(
                Paragraph(
                    age_analysis.get("basis")
                    or "Age is not carried by this source, so no career-stage "
                       "judgement is made.",
                    self.styles["Caveat"],
                )
            )

        injury = data.get("injury_risk_factors") or {}
        level = injury.get("risk_level")
        if level:
            line = f"<b>Injury risk:</b> {level}"
            score = injury.get("risk_score")
            if isinstance(score, (int, float)):
                line += f" (score {score})"
            if injury.get("basis"):
                line += f". {injury['basis']}"
            elements.append(Paragraph(line, self.styles["BodyText"]))
            elements.append(Spacer(1, 0.2 * inch))
        elif injury:
            # "(score 0)" on an unassessed risk reads as a clean bill of health.
            elements.append(
                Paragraph(
                    injury.get("basis")
                    or "Injury risk not assessed: no age, no injury history and "
                       "no workload in this source.",
                    self.styles["Caveat"],
                )
            )
            elements.append(Spacer(1, 0.2 * inch))

        return elements

    def _generate_market_analysis(self, data: Dict[str, Any]) -> list:
        """Generate market analysis section."""
        elements = []

        elements.append(Paragraph("Market Analysis", self.styles["SectionHeader"]))

        # Current market value. None when there is nothing to price from -
        # no client fee and no index - and the generator says why in `basis`.
        # The default of 0 never applied (the key is present and holds None)
        # and :,.0f on None took the whole export down.
        market_value = data.get("current_market_value")
        value_text = (f"€{market_value:,.0f}"
                      if isinstance(market_value, (int, float)) else "n/a")
        elements.append(
            Paragraph(
                f"<b>Current Market Value:</b> {value_text}",
                self.styles["BodyText"],
            )
        )
        basis = data.get("basis")
        if basis and not isinstance(market_value, (int, float)):
            elements.append(Paragraph(f"<i>{basis}</i>", self.styles["BodyText"]))
        elements.append(Spacer(1, 0.1 * inch))

        # Value assessment
        value_assessment = data.get("value_assessment", {})
        if value_assessment:
            assessment = value_assessment.get("assessment", "N/A")
            elements.append(
                Paragraph(f"<b>Assessment:</b> {assessment}", self.styles["BodyText"])
            )
            elements.append(Spacer(1, 0.2 * inch))

        return elements

    def _generate_comparison_analysis(self, data: Dict[str, Any]) -> list:
        """Generate comparison analysis section.

        Only printed the upgrade verdict, discarding the real positional peers
        and league percentile the generator now computes from the database.
        """
        elements = [Paragraph("Comparison Analysis", self.styles["SectionHeader"])]

        squad = data.get("squad_comparison", {})
        if squad:
            elements.append(
                Paragraph(
                    f"<b>Versus peers:</b> {squad.get('performance_improvement', 'n/a')}"
                    f" — {squad.get('immediate_impact', '')}",
                    self.styles["BodyText"],
                )
            )
            basis = squad.get("basis")
            if basis:
                elements.append(Paragraph(f"<i>{basis}</i>", self.styles["BodyText"]))
            for peer in squad.get("current_options", [])[:5]:
                if isinstance(peer, dict):
                    elements.append(
                        Paragraph(
                            f"• {peer.get('name', 'Unknown')} ({peer.get('team', '')}):"
                            f" index {peer.get('performance_index', 'n/a')}",
                            self.styles["BodyText"],
                        )
                    )
            elements.append(Spacer(1, 0.15 * inch))

        league = data.get("league_comparison", {})
        if league:
            percentile = league.get("league_percentile")
            percentile_text = f"{ordinal(percentile)} percentile" if percentile is not None else "n/a"
            elements.append(
                Paragraph(
                    f"<b>Standing among peers:</b> {percentile_text} — "
                    f"{league.get('vs_top_performers', '')}. {league.get('statistical_rank', '')}",
                    self.styles["BodyText"],
                )
            )
            elements.append(Spacer(1, 0.15 * inch))

        upgrade = data.get("upgrade_assessment", "")
        if upgrade:
            elements.append(Paragraph(f"<b>Assessment:</b> {upgrade}", self.styles["BodyText"]))
            elements.append(Spacer(1, 0.2 * inch))

        return elements

    def _generate_risk_assessment(self, data: Dict[str, Any]) -> list:
        """Generate risk assessment section."""
        elements = []

        elements.append(Paragraph("Risk Assessment", self.styles["SectionHeader"]))

        # Overall risk
        # Both can be absent now: a risk averaged over no assessable sub-risk
        # has no level and no score, and formatting None with :.1f raises.
        risk_level = data.get("overall_risk_level") or "Not assessed"
        risk_score = data.get("risk_score")
        # "of 100", and no decimal: the sub-risks are weighted flags in units
        # of ten and fifteen, so a tenth of a point is precision the inputs do
        # not have. The web interface printed the same figure with a per-cent
        # sign, which made it read as a probability; the two now agree, on the
        # convention the field uses when a model has no observed outcomes to
        # calibrate against.
        score_text = (f"{round(risk_score)} of 100"
                      if isinstance(risk_score, (int, float)) else "—")

        risk_data = [
            ["Risk Level:", risk_level],
            ["Risk Score:", score_text],
        ]

        risk_table = Table(risk_data, colWidths=[2 * inch, 4 * inch])
        # A risk averaged over four of five sub-risks is not the same claim as
        # one averaged over five, and the reader is entitled to know which.
        _basis = data.get("risk_basis")
        risk_table.setStyle(
            TableStyle(
                [
                    ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                    ("FONTNAME", (1, 0), (1, -1), "Helvetica"),
                    ("FONTSIZE", (0, 0), (-1, -1), 11),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                    ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f8f9fa")),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                    ("TOPPADDING", (0, 0), (-1, -1), 8),
                ]
            )
        )
        elements.append(risk_table)
        if _basis:
            elements.append(Paragraph(_basis, self.styles["Caveat"]))
        elements.append(Spacer(1, 0.2 * inch))

        # Mitigation plan
        mitigation = data.get("mitigation_plan", [])
        if mitigation:
            elements.append(Paragraph("<b>Mitigation Plan:</b>", self.styles["SubSection"]))
            for item in mitigation:
                elements.append(Paragraph(f"• {item}", self.styles["BodyText"]))
            elements.append(Spacer(1, 0.2 * inch))

        return elements

    def _generate_negotiation_strategy(self, data: Dict[str, Any]) -> list:
        """Generate negotiation strategy section."""
        elements = []

        elements.append(Paragraph("Negotiation Strategy", self.styles["SectionHeader"]))

        # With no fee the generator returns the section's shape with None in
        # each part and the reason in `basis`. `.get(key, {})` does not cover
        # a key that is present and None, so each falls back with `or`.
        if data.get("offer_strategy") is None and data.get("basis"):
            elements.append(Paragraph(data["basis"], self.styles["Caveat"]))

        # Offer strategy
        offer_strategy = data.get("offer_strategy") or {}
        if offer_strategy:
            elements.append(Paragraph("<b>Offer Strategy:</b>", self.styles["SubSection"]))
            for key, value in offer_strategy.items():
                # walk_away_price is the maximum offer by definition, so
                # printing both listed one price twice under two names. The
                # basis is a sentence, not a line item: it goes below as a
                # caveat rather than as a bullet with a label in Title Case.
                if key in ("walk_away_price", "basis"):
                    continue
                if value is None:
                    continue
                label = key.replace('_', ' ').title()
                if isinstance(value, dict):
                    # Nested structure (e.g. payment_structure): render sub-items
                    parts = []
                    for sub_key, sub_value in value.items():
                        sub_label = sub_key.replace('_', ' ').title()
                        if isinstance(sub_value, (int, float)):
                            parts.append(f"{sub_label}: {sub_value}")
                        else:
                            parts.append(f"{sub_label}: {sub_value}")
                    display = ", ".join(parts)
                elif isinstance(value, (int, float)):
                    display = f"€{value:,.0f}"
                else:
                    display = str(value)
                elements.append(
                    Paragraph(
                        f"• {label}: {display}",
                        self.styles["BodyText"],
                    )
                )
            elements.append(Spacer(1, 0.1 * inch))

        # Timeline
        if offer_strategy.get("basis"):
            elements.append(Paragraph(offer_strategy["basis"], self.styles["Caveat"]))

        timeline = data.get("timeline") or {}
        if timeline:
            elements.append(Paragraph("<b>Timeline:</b>", self.styles["SubSection"]))
            # "urgency" and "basis" describe the schedule; they are not
            # phases of it, and this loop would otherwise print them as two
            # more bullet points between the dates.
            for phase, date in timeline.items():
                if phase in ("urgency", "basis"):
                    continue
                elements.append(
                    Paragraph(
                        f"• {phase.replace('_', ' ').title()}: {date}",
                        self.styles["BodyText"],
                    )
                )
            if timeline.get("basis"):
                elements.append(
                    Paragraph(timeline["basis"], self.styles["Caveat"])
                )
            elements.append(Spacer(1, 0.1 * inch))

        # Tactics
        tactics = data.get("tactics") or []
        if tactics:
            elements.append(Paragraph("<b>Tactics:</b>", self.styles["SubSection"]))
            for tactic in tactics:
                elements.append(Paragraph(f"• {tactic}", self.styles["BodyText"]))

        return elements
