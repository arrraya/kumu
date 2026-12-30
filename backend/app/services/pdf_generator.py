"""PDF export of a scouting report.

WHO READS IT
------------
A sporting director, in a meeting, away from the screen. The first page has to
carry the decision by itself: what Kumü concluded, what supports it, what
argues against it, and what the move costs. The pages after it are the
evidence, one question each, and the last says what could not be known.

The export used to follow the generator's sections one per page, which gave
nine pages, most of them half empty, in a palette and typeface that belonged
to no other part of the product.

RULES KEPT FROM BEFORE
----------------------
* An absence is printed as an absence. No zero, no dash without its reason.
* A caveat sits beside the figure it qualifies, and is silent when the figure
  is complete.
* Reports stored by older versions still open: every key is optional.
"""
from datetime import datetime
from io import BytesIO
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import (
    BaseDocTemplate,
    Flowable,
    Frame,
    CondPageBreak,
    KeepTogether,
    NextPageTemplate,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

from reportlab.platypus.flowables import _listWrapOn

from app.services.scouting_report_generator import ordinal

# ------------------------------------------------------------------ typeface
#
# Archivo, the interface's own family, at the four width and weight steps the
# report uses. Shipped with the service: the base image has no fonts, and
# Helvetica cannot spell half the squad ("ć", "ş", "ł").
_FONTS = Path(__file__).resolve().parent.parent / "assets" / "fonts"
TEXT, BOLD, NARROW, WIDE = (
    "Archivo-Regular", "Archivo-SemiBold", "Archivo-Narrow", "Archivo-Wide")
for _name in (TEXT, BOLD, NARROW, WIDE):
    pdfmetrics.registerFont(TTFont(_name, str(_FONTS / f"{_name}.ttf")))
pdfmetrics.registerFontFamily(TEXT, normal=TEXT, bold=BOLD, italic=TEXT, boldItalic=BOLD)

# ------------------------------------------------------------------- palette
#
# The interface's desert, turned over for paper: dark ink on white, so a page
# prints without flooding it. The dark ground appears once, on the opening.
INK = colors.HexColor("#21160C")
MUTED = colors.HexColor("#64523F")
FAINT = colors.HexColor("#85705A")
HAIR = colors.HexColor("#DDD0BD")
WASH = colors.HexColor("#F6F0E6")
TRACK = colors.HexColor("#EBE0CF")
CLAY = colors.HexColor("#C2602A")
OASIS = colors.HexColor("#33689E")
NIGHT = colors.HexColor("#17110B")
SAND = colors.HexColor("#F6EDDF")
SAND_MUTED = colors.HexColor("#C9B79F")
FLAG = colors.HexColor("#8F6210")
LOSS = colors.HexColor("#A93B2B")

PAGE_W, PAGE_H = A4
MARGIN = 50
WIDTH = PAGE_W - 2 * MARGIN
BAND = 184          # the dark opening on page one
GAP = 26            # between the two columns
HALF = (WIDTH - GAP) / 2
FRAME_H = PAGE_H - 48 - 52


def _style(name: str, font: str, size: float, lead: float, color=INK, **kw) -> ParagraphStyle:
    return ParagraphStyle(name, fontName=font, fontSize=size, leading=lead, textColor=color, **kw)


BODY = _style("body", TEXT, 10, 14.5)
SOFT = _style("soft", TEXT, 10, 14.5, MUTED)
SMALL = _style("small", TEXT, 9, 12.6, MUTED)
NOTE = _style("note", TEXT, 9, 12.6, FLAG)
LABEL = _style("label", NARROW, 9, 12, MUTED)
H1 = _style("h1", WIDE, 20, 24, spaceAfter=7)
H2 = _style("h2", WIDE, 11.5, 15, spaceAfter=5)
STRONG = _style("strong", BOLD, 10, 14.5)
RIGHT = _style("right", BOLD, 10, 14.5, alignment=2)


# ------------------------------------------------------------------- helpers

def is_num(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def t(v: Any) -> str:
    """Any value as text that is safe inside a Paragraph."""
    return escape(str(v)) if v is not None else ""


def money(v: Any) -> str:
    """The interface's rule, so one fee reads the same on screen and paper."""
    if not is_num(v) or v <= 0:
        return "n/a"
    if v >= 1e9:
        return f"€{v / 1e9:.2f}B"
    return f"€{v / 1e6:.1f}M" if v >= 1e6 else f"€{round(v / 1e3)}K"


def human_date(v: Any) -> str:
    """'30 December 2026'. It was printed as 2026-12-30T18:01:34.738011."""
    try:
        d = datetime.fromisoformat(str(v))
    except ValueError:
        return str(v or "")
    return f"{d.day} {d.strftime('%B %Y')}"


def sentence(v: Any) -> str:
    """'STRONGLY RECOMMENDED' reads as shouting; the word does the work."""
    s = str(v or "").strip()
    return s[:1].upper() + (s[1:].lower() if s.isupper() else s[1:])


def market_name(v: Any) -> str:
    known = {"a_league": "A-League", "la_liga": "La Liga", "mls": "MLS",
             "liga_mx": "Liga MX", "serie_a": "Serie A", "ligue_1": "Ligue 1"}
    return known.get(str(v), str(v or "unknown").replace("_", " ").title())


def provider_name(v: Any) -> Optional[str]:
    if not v:
        return None
    s = str(v).lower()
    if "statsbomb" in s or s.startswith("wc"):
        return "StatsBomb"
    if "skillcorner" in s:
        return "SkillCorner"
    return str(v).replace("_", " ").replace("-", " ").title()


def fit_font(text: str, font: str, size: float, width: float, floor: float = 14) -> float:
    while size > floor and pdfmetrics.stringWidth(text, font, size) > width:
        size -= 0.5
    return size


def clip(text: str, font: str, size: float, width: float) -> str:
    if pdfmetrics.stringWidth(text, font, size) <= width:
        return text
    while text and pdfmetrics.stringWidth(text + "…", font, size) > width:
        text = text[:-1]
    return text.rstrip() + "…"


# ------------------------------------------------------------------ flowables

class Drawn(Flowable):
    """A flowable of fixed height that fills the width it is given.

    `text` holds what the drawing says in words, which is what a test, and any
    tool reading the elements rather than the page, can see.
    """
    height = 0.0

    def __init__(self, height: float, text: str = ""):
        super().__init__()
        self.height = height
        self.text = text
        self.width = WIDTH

    def wrap(self, aw, ah):
        self.width = aw
        return aw, self.height

    def say(self, x, y, s, font=TEXT, size=9.0, color=INK, align="l"):
        c = self.canv
        c.setFillColor(color)
        c.setFont(font, size)
        {"l": c.drawString, "r": c.drawRightString, "c": c.drawCentredString}[align](x, y, s)


class Scale(Drawn):
    """One figure placed on its 0-100 scale, with what the scale is cut into.

    A compatibility of 77.6 means little alone. Drawn between the thresholds
    that decide the verdict, it shows how near the line it falls.
    """

    def __init__(self, value: Optional[float], label: str, figure: str,
                 cuts: List[Tuple[float, str]], color=CLAY):
        super().__init__(82, f"{figure} {label}")
        self.value, self.label, self.figure = value, label, figure
        self.cuts, self.color = cuts, color

    def draw(self):
        c, w = self.canv, self.width
        self.say(0, 50, self.figure, WIDE, 32 if is_num(self.value) else 17)
        fw = pdfmetrics.stringWidth(self.figure, WIDE, 32 if is_num(self.value) else 17)
        self.say(fw + 9, 50, self.label, NARROW, 10, MUTED)
        y = 26
        c.setFillColor(TRACK)
        c.roundRect(0, y, w, 6, 3, stroke=0, fill=1)
        if is_num(self.value):
            x = w * max(0, min(100, self.value)) / 100
            c.setFillColor(self.color)
            c.roundRect(0, y, max(6, x), 6, 3, stroke=0, fill=1)
        for at, name in self.cuts:
            x = w * at / 100
            c.setStrokeColor(colors.white)
            c.setLineWidth(1.4)
            c.line(x, y - 1, x, y + 7)
            c.setStrokeColor(FAINT)
            c.setLineWidth(0.6)
            c.line(x, y - 5, x, y - 1.5)
            self.say(x, y - 14, name, NARROW, 7.8, FAINT, "c")


class Percentiles(Drawn):
    """Each metric placed in its band of the position, on one shared scale.

    The benchmarks hold five thresholds, so what a metric really has is a band:
    a stored 90 means "above nine in ten", and a stored 10 means "under the
    first quarter". Drawing either as a point would claim a rank nobody
    computed. The band is filled instead, and named in words.
    """
    ROW = 21
    BANDS = {10: (0, 25, "Bottom quarter"), 25: (25, 50, "Below typical"),
             50: (50, 75, "Above typical"), 75: (75, 90, "Top quarter"),
             90: (90, 100, "Top tenth")}

    def __init__(self, pairs: List[Tuple[str, float]]):
        super().__init__(len(pairs) * self.ROW + 26,
                         "; ".join(f"{n} {ordinal(v)} percentile" for n, v in pairs))
        self.pairs = pairs

    def draw(self):
        c, w = self.canv, self.width
        x0, x1 = 142, w - 92
        span, top = x1 - x0, self.height - 6
        base = top - len(self.pairs) * self.ROW
        for i, (name, v) in enumerate(self.pairs):
            y = top - (i + 0.5) * self.ROW
            self.say(0, y - 3, clip(name, TEXT, 9.5, x0 - 14), TEXT, 9.5)
            c.setFillColor(TRACK)
            for lo, hi, _ in self.BANDS.values():
                c.rect(x0 + span * lo / 100, y - 4, span * (hi - lo) / 100 - 1.5, 8, stroke=0, fill=1)
            c.setFillColor(CLAY if v >= 50 else OASIS)
            if v in self.BANDS:
                lo, hi, words = self.BANDS[v]
                c.rect(x0 + span * lo / 100, y - 4, span * (hi - lo) / 100 - 1.5, 8, stroke=0, fill=1)
            else:
                # An exact rank, as older reports and the overall one carry.
                words = ordinal(v)
                c.circle(x0 + span * max(0, min(100, v)) / 100, y, 4.6, stroke=0, fill=1)
            self.say(w, y - 3.2, words, BOLD, 9.4, INK, "r")
        c.setStrokeColor(MUTED)
        c.setLineWidth(1)
        x = x0 + span / 2 - 0.75
        c.line(x, base + 3, x, top)
        for m, word in ((0, "Lowest"), (50, "Typical"), (100, "Highest")):
            self.say(x0 + span * m / 100, base - 7, word, NARROW, 8, FAINT, {0: "l", 50: "c", 100: "r"}[m])


class Pitch(Drawn):
    """The zones he works in and the passes he repeats, attacking to the right."""

    def __init__(self, profile: Dict[str, Any]):
        super().__init__(WIDTH * 0.46, "Touch zones and strongest passing links")
        self.p = profile

    def wrap(self, aw, ah):
        self.width, self.height = aw, aw * 80 / 120
        return aw, self.height

    def draw(self):
        c, w, h, p = self.canv, self.width, self.height, self.p
        grid = p.get("grid") or {}
        cols, rows = grid.get("cols", 6), grid.get("rows", 4)
        cw, ch = w / cols, h / rows
        zones = {int(z): n for z, n in (p.get("touch_zones") or {}).items() if is_num(n)}
        top = max(zones.values(), default=0) or 1
        c.setFillColor(WASH)
        c.rect(0, 0, w, h, stroke=0, fill=1)
        for z, n in zones.items():
            c.setFillColor(CLAY, alpha=0.04 + 0.72 * (n / top) ** 1.6)
            c.rect((z % cols) * cw, h - (z // cols + 1) * ch, cw, ch, stroke=0, fill=1)
        c.setFillAlpha(1)
        u = w / 120
        c.setStrokeColor(colors.HexColor("#B7A388"))
        c.setLineWidth(0.8)
        c.rect(0, 0, w, h, stroke=1, fill=0)
        c.line(w / 2, 0, w / 2, h)
        c.circle(w / 2, h / 2, 9.15 * u, stroke=1, fill=0)
        for x in (0, w - 16.5 * u):
            c.rect(x, h / 2 - 20 * u, 16.5 * u, 40 * u, stroke=1, fill=0)

        def centre(z):
            return (z % cols + 0.5) * cw, h - (z // cols + 0.5) * ch

        links = []
        for key, n in (p.get("pass_flows") or {}).items():
            a, _, b = str(key).partition("-")
            if a.isdigit() and b.isdigit() and a != b and is_num(n):
                links.append((n, int(a), int(b)))
        links = sorted(links, reverse=True)[:9]
        for n, a, b in links:
            (ax, ay), (bx, by) = centre(a), centre(b)
            dx, dy = bx - ax, by - ay
            d = (dx * dx + dy * dy) ** 0.5 or 1
            ux, uy = dx / d, dy / d
            # Offset sideways so a pass and its return are two lines, not one.
            ox, oy = -uy * 2.4, ux * 2.4
            sx, sy, ex, ey = ax + ux * 6 + ox, ay + uy * 6 + oy, bx - ux * 9 + ox, by - uy * 9 + oy
            c.setStrokeColor(INK)
            c.setFillColor(INK)
            c.setLineWidth(0.6 + 1.5 * n / links[0][0])
            c.line(sx, sy, ex, ey)
            path = c.beginPath()
            path.moveTo(ex + ux * 5, ey + uy * 5)
            path.lineTo(ex - uy * 2.8, ey + ux * 2.8)
            path.lineTo(ex + uy * 2.8, ey - ux * 2.8)
            path.close()
            c.drawPath(path, stroke=0, fill=1)


class OfferLine(Drawn):
    """Opening, target and ceiling on one line of money.

    Three prices in three boxes hide the distance between them, and the
    distance is the room there is to negotiate.
    """

    def __init__(self, offers: List[Tuple[str, float]], value: Optional[float]):
        super().__init__(74, "; ".join(f"{n} {money(v)}" for n, v in offers))
        self.offers, self.value = offers, value

    def draw(self):
        c, w = self.canv, self.width
        lo, hi = self.offers[0][1], self.offers[-1][1]
        inset = 44
        y = 34

        def at(v):
            return inset + (w - 2 * inset) * ((v - lo) / (hi - lo) if hi > lo else 0.5)

        c.setStrokeColor(TRACK)
        c.setLineWidth(6)
        c.setLineCap(1)
        c.line(at(lo), y, at(hi), y)
        c.setLineCap(0)
        for i, (name, v) in enumerate(self.offers):
            last = i == len(self.offers) - 1
            c.setFillColor(LOSS if last else CLAY)
            c.setStrokeColor(colors.white)
            c.setLineWidth(1.5)
            c.circle(at(v), y, 6.5, stroke=1, fill=1)
            self.say(at(v), y + 16, money(v), WIDE, 16, INK, "c")
            self.say(at(v), y - 20, name, NARROW, 9, MUTED, "c")


class Projection(Drawn):
    """The projected value by year, from today's, each point named."""

    def __init__(self, points: List[Tuple[str, float]]):
        super().__init__(112, "; ".join(f"{n} {money(v)}" for n, v in points))
        self.points = points

    def draw(self):
        c, w = self.canv, self.width
        top = max(v for _, v in self.points)
        inset, base, tall = 18, 20, 62
        step = (w - 2 * inset) / max(1, len(self.points) - 1)
        xy = [(inset + i * step, base + 8 + tall * v / top) for i, (_, v) in enumerate(self.points)]
        c.setStrokeColor(HAIR)
        c.setLineWidth(0.6)
        c.line(0, base, w, base)
        c.setStrokeColor(CLAY)
        c.setLineWidth(1.8)
        for (x1, y1), (x2, y2) in zip(xy, xy[1:]):
            c.line(x1, y1, x2, y2)
        for (x, y), (name, v) in zip(xy, self.points):
            c.setFillColor(CLAY)
            c.setStrokeColor(colors.white)
            c.setLineWidth(1.2)
            c.circle(x, y, 3.8, stroke=1, fill=1)
            self.say(x, y + 8, money(v), BOLD, 8.4, INK, "c")
            self.say(x, base - 12, name, NARROW, 8, FAINT, "c")


class RiskRows(Drawn):
    """Five risks on one scale, worst first, with the unassessed ones last."""
    ROW = 22

    def __init__(self, rows: List[Tuple[str, Optional[float], Optional[str]]]):
        super().__init__(len(rows) * self.ROW, "; ".join(
            f"{n}: {l or 'not assessed'}" for n, _, l in rows))
        self.rows = rows

    def draw(self):
        c, w = self.canv, self.width
        x0, x1 = 118, w - 150
        for i, (name, score, level) in enumerate(self.rows):
            y = self.height - (i + 0.5) * self.ROW
            self.say(0, y - 3, name, TEXT, 9.8)
            if is_num(score) and level:
                color = LOSS if level not in ("Low", "Moderate") else CLAY if level == "Moderate" else FAINT
                c.setFillColor(TRACK)
                c.roundRect(x0, y - 3, x1 - x0, 6, 3, stroke=0, fill=1)
                c.setFillColor(color)
                c.roundRect(x0, y - 3, max(6, (x1 - x0) * min(100, score) / 100), 6, 3, stroke=0, fill=1)
                self.say(x1 + 14, y - 3, level, BOLD, 9.8)
                self.say(w, y - 3, f"{round(score)} of 100", TEXT, 9.4, MUTED, "r")
            else:
                c.setStrokeColor(FAINT)
                c.setLineWidth(0.7)
                c.setDash(2, 3)
                c.line(x0, y, x1, y)
                c.setDash()
                self.say(x1 + 14, y - 3, "Not assessed", TEXT, 9.8, MUTED)


class _CountedCanvas(Canvas):
    """Holds pages back until the total is known, for 'page 2 of 5'."""

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self._held = []

    def showPage(self):
        self._held.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        for state in self._held:
            self.__dict__.update(state)
            self.setFont(NARROW, 8.5)
            self.setFillColor(FAINT)
            self.drawRightString(PAGE_W - MARGIN, 26, f"Page {self._pageNumber} of {len(self._held)}")
            super().showPage()
        super().save()


def columns(left: list, right: list, widths=(HALF, HALF)) -> Table:
    tb = Table([[left, "", right]], colWidths=[widths[0], GAP, widths[1]])
    tb.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
    ]))
    return tb


def ruled(rows: List[list], widths: List[float], pad: float = 5) -> Table:
    tb = Table(rows, colWidths=widths)
    tb.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, -2), 0.5, HAIR),
        ("LEFTPADDING", (0, 0), (0, -1), 0), ("RIGHTPADDING", (-1, 0), (-1, -1), 0),
        ("LEFTPADDING", (1, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), pad), ("BOTTOMPADDING", (0, 0), (-1, -1), pad),
    ]))
    return tb


def bullets(items: List[str], style=BODY, color=CLAY) -> list:
    out = []
    st = ParagraphStyle("b", parent=style, leftIndent=11, bulletIndent=0, spaceAfter=3.5,
                        bulletFontName=BOLD, bulletColor=color)
    for i in items:
        out.append(Paragraph(i, st, bulletText="•"))
    return out


def measure(section: list) -> float:
    """How tall a run of elements will be on the page.

    KeepTogether answers wrap() with a height no page has, which is how it
    forces a split decision, so its contents are measured instead of it.
    """
    flat: list = []
    for e in section:
        flat.extend(e._content if isinstance(e, KeepTogether) else [e])
    return _listWrapOn(flat, WIDTH, Canvas(BytesIO()))[1]


class PDFReportGenerator:
    """Builds the PDF from a stored report. Holds no state between reports."""

    # Fit thresholds, as the generator applies them to reach its verdict.
    CUTS = [(65, "65"), (75, "75"), (85, "85")]

    # ----------------------------------------------------------- reading data

    def _percentiles_from(self, report_data: Dict[str, Any]) -> list:
        """Every per-metric percentile the report carries, in a stable order.

        They live under position_specific_analysis, one block per category. A
        metric with no benchmark carries None and is left out rather than
        drawn at zero. Older reports, still opened by GET /{id}, carried a
        flat block; the single overall rank is the last resort.
        """
        stats = report_data.get("statistical_overview") or {}
        out = []
        psa = stats.get("position_specific_analysis")
        if isinstance(psa, dict):
            for metrics in psa.values():
                if not isinstance(metrics, dict):
                    continue
                for name, info in metrics.items():
                    v = info.get("percentile") if isinstance(info, dict) else None
                    if is_num(v):
                        out.append((name.replace("_", " ").capitalize(), v))
        if not out:
            for key in ("percentile_rankings", "percentiles", "metric_percentiles"):
                block = stats.get(key)
                if isinstance(block, dict):
                    for name, value in block.items():
                        v = value.get("percentile") if isinstance(value, dict) else value
                        if is_num(v):
                            out.append((name.replace("_", " ").capitalize(), v))
                    break
        overall = ((report_data.get("comparison_analysis") or {}).get("league_comparison") or {}).get("league_percentile")
        if not out and is_num(overall):
            out.append(("Overall", overall))
        return out

    def _against(self, report: Dict[str, Any]) -> List[str]:
        """What in this same report argues against its own verdict.

        The verdict follows the fit score, capped for a low rank. A player can
        clear both and still carry a poor style fit or a negative return, and a
        page that does not say so is one a director finds out about later. Every line here is a figure printed elsewhere in the report.
        """
        out = []
        summary = report.get("executive_summary") or {}
        pct = summary.get("overall_percentile")
        if is_num(pct) and pct < 40:
            out.append(f"He ranks in the {ordinal(pct)} percentile for his position.")
        comp = report.get("comparison_analysis") or {}
        squad = comp.get("squad_comparison") or {}
        gain = squad.get("performance_improvement_pct")
        if is_num(gain) and gain < 0:
            who = ("the club's own players there" if "already in the squad" in str(squad.get("basis"))
                   else "a typical player in the position")
            out.append(f"His index is {abs(gain):.1f}% below {who}.")
        style = (report.get("tactical_analysis") or {}).get("style_compatibility") or {}
        s = style.get("compatibility_score")
        if is_num(s) and s < 50:
            out.append(f"Style fit scores {s:.1f} of 100 on the demands that could be measured.")
        roi = ((report.get("market_analysis") or {}).get("roi_analysis") or {}).get("roi_percentage")
        if is_num(roi) and roi < 0:
            out.append(f"The projected return is negative, −{abs(roi):.1f}%.")
        form = (report.get("statistical_overview") or {}).get("form_trajectory") or {}
        if str(form.get("trend") or "").lower() == "declining":
            out.append("His match ratings are declining.")
        cons = (report.get("statistical_overview") or {}).get("consistency_rating") or {}
        if "inconsistent" in str(cons.get("rating") or "").lower():
            out.append("His ratings vary widely from match to match.")
        for name, r in ((report.get("risk_assessment") or {}).get("risk_factors") or {}).items():
            if isinstance(r, dict) and str(r.get("level") or "") not in ("", "None", "Low", "Moderate"):
                out.append(f"{name.replace('_risk', '').replace('_', ' ').capitalize()} risk is {str(r['level']).lower()}.")
        return out[:5]

    def _supports(self, report: Dict[str, Any]) -> List[str]:
        """The other side of the ledger, from the same figures."""
        out = []
        pct = (report.get("executive_summary") or {}).get("overall_percentile")
        if is_num(pct) and pct >= 60:
            out.append(f"He ranks in the {ordinal(pct)} percentile for his position.")
        squad = (report.get("comparison_analysis") or {}).get("squad_comparison") or {}
        gain = squad.get("performance_improvement_pct")
        if is_num(gain) and gain > 0:
            who = ("the club's own players there" if "already in the squad" in str(squad.get("basis"))
                   else "a typical player in the position")
            out.append(f"His index is {gain:.1f}% above {who}.")
        tac = report.get("tactical_analysis") or {}
        form = tac.get("formation_compatibility") or {}
        if form.get("club_needs_position"):
            out.append("The club declares a need in his position.")
        if form.get("fit") == "Natural" and form.get("note"):
            out.append(t(form["note"]))
        s = (tac.get("style_compatibility") or {}).get("compatibility_score")
        if is_num(s) and s >= 65:
            out.append(f"Style fit scores {s:.1f} of 100 on the demands that could be measured.")
        best = sorted((p for p in self._percentiles_from(report) if p[1] >= 75 and p[0] != "Overall"),
                      key=lambda p: -p[1])[:2]
        if best:
            out.append("Strongest at " + " and ".join(n.lower() for n, _ in best)
                       + (", in the top tenth for his position." if all(v >= 90 for _, v in best)
                          else ", in the top quarter for his position."))
        for f in (report.get("executive_summary") or {}).get("key_findings") or []:
            text = f.get("text", "") if isinstance(f, dict) else str(f)
            if "comfortably within budget" in text:
                mark = " <font color='#8F6210'>Estimated.</font>" if isinstance(f, dict) and f.get("origin") == "estimated" else ""
                out.append(t(text) + "." + mark)
        return out[:5]

    # ------------------------------------------------------------ page 1

    def _generate_executive_summary(self, data: Dict[str, Any], report: Optional[Dict[str, Any]] = None) -> list:
        """The decision: verdict, both scales, the ledger and the next step."""
        report = report or {"executive_summary": data}
        el: list = []
        score, pct = data.get("match_score"), data.get("overall_percentile")
        verdict = data.get("recommendation")

        el.append(Paragraph(t(sentence(verdict)) if verdict else "No recommendation",
                            _style("verdict", WIDE, 27, 34)))
        if verdict and data.get("action"):
            el.append(Paragraph(t(data["action"]) + ".", _style("act", TEXT, 12, 17, MUTED)))
        elif not verdict:
            el.append(Paragraph(t(data.get("basis") or "No fit score was available for this player and club."), SOFT))
        el.append(Spacer(1, 20))

        el.append(columns(
            [Scale(score, "fit with the club", f"{score:.1f}%" if is_num(score) else "Not scored",
                   self.CUTS if is_num(score) else [])],
            [Scale(pct, "percentile in his position",
                   ordinal(pct) if is_num(pct) else "Not ranked",
                   [(50, "Typical")] if is_num(pct) else [], OASIS)],
        ))
        if data.get("verdict_basis"):
            el.append(Paragraph(t(data["verdict_basis"]), NOTE))
        elif is_num(score):
            line = "The verdict follows the fit: 65 is conditional, 75 recommended, 85 strongly recommended."
            # A report stored before the cap keeps the verdict it was issued
            # with, so it is not told about a rule it does not obey.
            if not (is_num(pct) and pct < 25 and score >= 75):
                line += " Below the 25th percentile in his position it stops at conditional."
            el.append(Paragraph(line, SMALL))
        # Beside the score it qualifies, and silent at full coverage: a caveat
        # that is always there is decoration.
        if data.get("match_basis"):
            el.append(Paragraph(t(data["match_basis"]), NOTE))
        el.append(Spacer(1, 24))

        plus, minus = self._supports(report), self._against(report)
        if plus or minus:
            none = "Nothing in the measured figures."
            el.append(columns(
                [Paragraph("What supports it" if verdict else "In his favour", H2)] + (bullets(plus) if plus else [Paragraph(none, SOFT)]),
                [Paragraph("What argues against it" if verdict else "Against him", H2)] + (bullets(minus, color=OASIS) if minus else [Paragraph(none, SOFT)]),
            ))
            el.append(Spacer(1, 24))

        offer = (report.get("negotiation_strategy") or {}).get("offer_strategy") or {}
        line = self._offers(offer)
        if line:
            el.append(KeepTogether([Paragraph("What to offer", H2), Spacer(1, 6),
                                    OfferLine(line, None),
                                    Paragraph(self._price_origin(report), SMALL)]))
        if data.get("executive_statement") and not (plus or minus):
            el.append(Paragraph(t(data["executive_statement"]), BODY))
        return el

    @staticmethod
    def _offers(offer: Dict[str, Any]) -> List[Tuple[str, float]]:
        rows = [("Open at", offer.get("opening_offer")), ("Aim for", offer.get("target_offer")),
                ("Walk away above", offer.get("maximum_offer"))]
        rows = [(n, float(v)) for n, v in rows if is_num(v) and v > 0]
        return rows if len(rows) == 3 else []

    @staticmethod
    def _price_origin(report: Dict[str, Any]) -> str:
        base = (report.get("market_analysis") or {}).get("market_basis") or {}
        out = "Kumü's estimate from performance and the market he leaves" \
              + (f" ({market_name(base['fee_market'])})" if base.get("fee_market") else "")
        for f in (report.get("executive_summary") or {}).get("key_findings") or []:
            if isinstance(f, dict) and "budget" in f.get("text", "") and f.get("origin") == "measured":
                out = "Built on the price the club supplied"
        return out + ". No observed transfer fee enters it."

    # ------------------------------------------------------------ page 2

    def _performance(self, report: Dict[str, Any]) -> list:
        stats = report.get("statistical_overview") or {}
        comp = report.get("comparison_analysis") or {}
        el = [Paragraph("How good is he?", H1)]
        pairs = self._percentiles_from(report)
        if pairs:
            basis = stats.get("percentile_basis") or ""
            el.append(Paragraph("Each figure is a rate per 90 minutes, ranked against players in his position. "
                                + t(basis), SOFT))
            el += [Spacer(1, 10), Percentiles(sorted(pairs, key=lambda p: -p[1])[:10])]
        else:
            el.append(Paragraph(t(stats.get("percentile_basis") or "No metric could be ranked for this player."), SOFT))
        if stats.get("metrics_basis"):
            el += [Spacer(1, 4), Paragraph(t(stats["metrics_basis"]), NOTE)]
        el.append(Spacer(1, 20))

        cons, form = stats.get("consistency_rating") or {}, stats.get("form_trajectory") or {}

        def fact(title, value, basis):
            return [Paragraph(title, LABEL),
                    Paragraph(t(value) if value else "Not assessed", _style("fv", WIDE, 14, 19, INK if value else MUTED)),
                    Paragraph(t(basis or ""), SMALL)]

        if cons or form:
            el += [columns(fact("Consistency", cons.get("rating"), cons.get("basis")),
                           fact("Form", form.get("trend"), form.get("basis"))), Spacer(1, 22)]

        squad, league = comp.get("squad_comparison") or {}, comp.get("league_comparison") or {}
        left, right = [], []
        if squad:
            in_squad = "already in the squad" in str(squad.get("basis"))
            left.append(Paragraph("Against the club's own players" if in_squad else "Against typical players in his position", H2))
            pctg = squad.get("performance_improvement_pct")
            if is_num(pctg):
                left.append(Paragraph(f"{pctg:+.1f}%".replace("-", "−"), _style("big", WIDE, 26, 32)))
                left.append(Paragraph(f"difference in performance index. {t(squad.get('immediate_impact') or '')}.", SOFT))
                if not in_squad:
                    left.append(Paragraph("This club has no squad on file, so the comparison uses players around the middle of the position.", NOTE))
            else:
                left.append(Paragraph(t(squad.get("basis") or "No comparison could be made."), SOFT))
            peers = [p for p in (squad.get("current_options") or []) if isinstance(p, dict)][:5]
            if peers:
                left.append(Spacer(1, 6))
                left.append(ruled([[Paragraph(t(p.get("name")), BODY),
                                    Paragraph(f"{p['performance_index']:.1f}" if is_num(p.get("performance_index")) else "n/a", RIGHT)]
                                   for p in peers], [HALF - 60, 60]))
        if league:
            right.append(Paragraph("Among everyone Kumü holds", H2))
            lp = league.get("league_percentile")
            if is_num(lp):
                right.append(Paragraph(ordinal(lp), _style("big2", WIDE, 26, 32)))
                right.append(Paragraph("percentile. " + t(league.get("statistical_rank") or "") + ".", SOFT))
            if league.get("basis"):
                right.append(Paragraph(t(league["basis"]), SMALL))
            if comp.get("upgrade_assessment"):
                right += [Spacer(1, 12), Paragraph("Taken together", H2),
                          Paragraph(t(comp["upgrade_assessment"]).replace(" - ", ": ") + ("" if str(comp["upgrade_assessment"]).endswith(".") else "."), BODY)]
        if left or right:
            el.append(columns(left or [Spacer(1, 1)], right or [Spacer(1, 1)]))
        return el

    # ------------------------------------------------------------ page 3

    def _fit(self, report: Dict[str, Any]) -> list:
        tac = report.get("tactical_analysis") or {}
        phys = report.get("physical_profile") or {}
        el = [Paragraph("Does he suit how they play?", H1), Spacer(1, 6)]
        form, style = tac.get("formation_compatibility") or {}, tac.get("style_compatibility") or {}

        left = [Paragraph("Formation", H2)]
        if form.get("fit"):
            left.append(Paragraph(t(form["fit"]), _style("ff", WIDE, 20, 26)))
        left.append(Paragraph(t(form.get("note") or "Formation not recorded."), SOFT))
        if form.get("club_needs_position") is not None:
            left.append(Paragraph("The club declares a need in this position." if form["club_needs_position"]
                                  else "The club does not list this position among its needs.", BODY))

        right = [Paragraph("Style", H2)]
        s, share = style.get("compatibility_score"), style.get("demand_share")
        if is_num(s):
            right.append(Paragraph(f"{s:.1f} <font size='10' name='{TEXT}' color='#64523F'>of 100</font>",
                                   _style("sf", WIDE, 20, 26)))
            if is_num(share) and share < 1:
                right.append(Paragraph(f"Scored on {share * 100:.0f}% of the style this club declares.", NOTE))
        if style.get("basis"):
            right.append(Paragraph(t(style["basis"]), SMALL))
        notes = [t(n) for n in (style.get("notes") or [])[:4]]
        if notes:
            right += [Spacer(1, 4)] + bullets(notes, SOFT)
        el += [columns(left, right), Spacer(1, 20)]

        profile = report.get("spatial_profile") or {}
        if profile.get("touch_zones") or profile.get("pass_flows"):
            el += [KeepTogether([
                Paragraph("Where he plays", H2), Pitch(profile), Spacer(1, 5),
                Paragraph("He attacks to the right. Darker zones are where he touches the ball most; arrows are the "
                          "completed passes he repeats, thicker when more frequent."
                          + (" Few passes were recorded, so read the shape loosely." if profile.get("reliable") is False else ""),
                          SMALL)]), Spacer(1, 18)]

        roles, flex = tac.get("role_suitability") or {}, tac.get("tactical_flexibility") or {}
        left = [Paragraph("Best role", H2),
                Paragraph(t(roles.get("best_role")), STRONG) if roles.get("best_role") else Spacer(1, 0),
                Paragraph(t((roles.get("recommendation") if roles.get("best_role") else None) or roles.get("basis") or "Not assessed."), SOFT)]
        right = [Paragraph("Character", H2),
                 Paragraph(t(style.get("player_style")), STRONG) if style.get("player_style") else Spacer(1, 0),
                 Paragraph(t(style.get("player_style_basis") or ("" if style.get("player_style") else "Not assessed.")), SOFT)]
        alts = flex.get("alternative_positions") or []
        if alts:
            right.append(Paragraph("Listed as cover for " + t(", ".join(alts)) + ".", SOFT))
        el.append(KeepTogether([columns(left, right)]))

        athletic = phys.get("athletic_scores") or {}
        if athletic:
            el += [Spacer(1, 18), Paragraph("Athletic profile", H2), ruled(
                [[Paragraph(t(k.replace("_", " ").capitalize()), BODY), Paragraph(t(v.get("rating") or ""), SOFT),
                  Paragraph(f"{v['score']:.0f}" if is_num(v.get("score")) else "n/a", RIGHT)]
                 for k, v in athletic.items() if isinstance(v, dict)], [WIDTH - 260, 200, 60])]
        return el

    # ------------------------------------------------------------ page 4

    def _money(self, report: Dict[str, Any]) -> list:
        mk, neg = report.get("market_analysis") or {}, report.get("negotiation_strategy") or {}
        el = [Paragraph("What is the move worth?", H1)]
        value = mk.get("current_market_value")
        if not is_num(value):
            el.append(Paragraph(t(mk.get("basis") or neg.get("basis") or "This player could not be valued."), SOFT))
            return el
        el += [Paragraph(self._price_origin(report), SOFT), Spacer(1, 12)]

        roi = mk.get("roi_analysis") or {}
        facts = [("Assessed value", money(value), "")]
        if is_num(roi.get("roi_percentage")):
            facts.append(("Projected return", f"{roi['roi_percentage']:+.1f}%".replace("-", "−"),
                          "over three years, resale included"))
        if roi.get("breakeven_period"):
            facts.append(("Breakeven", t(roi["breakeven_period"]), ""))
        wide = WIDTH / 3
        cells = [[Paragraph(n, LABEL), Paragraph(v, _style("mv", WIDE, 18, 24)), Paragraph(b, SMALL)] for n, v, b in facts]
        cells += [""] * (3 - len(cells))
        el.append(ruled([cells], [wide] * 3))
        el.append(Spacer(1, 16))

        proj = mk.get("value_projections") or {}
        pts = [("Today", float(value))] + [
            (f"Year {k.split('_')[-1]}", float(v["value"])) for k, v in proj.items()
            if isinstance(v, dict) and is_num(v.get("value"))]
        if len(pts) > 1:
            el += [KeepTogether([Paragraph("Where his value goes", H2), Projection(pts),
                                 Paragraph("Projected by Kumü from his age and index, not from observed sales.", SMALL)]), Spacer(1, 18)]
        elif mk.get("basis"):
            el += [Paragraph("Where his value goes", H2), Paragraph(t(mk["basis"]), NOTE), Spacer(1, 18)]

        base = mk.get("market_basis") or roi.get("market_basis") or {}
        notes = []
        if base.get("cross_market"):
            notes.append(f"The fee is priced in the {market_name(base.get('fee_market'))} market and his worth in the "
                         f"{market_name(base.get('value_market'))} market, so part of any return is the gap between the two.")
        if "curated" in (base.get("fee_anchor_source"), base.get("value_anchor_source")):
            notes.append("At least one market level was set by judgement and will be replaced when enough prices are observed.")
        va = mk.get("value_assessment") or {}
        if is_num(va.get("value_ratio")) and va.get("assessment"):
            notes.append(f"Against valued peers: {t(va['assessment']).lower()}.")
        if notes:
            el += bullets(notes, SOFT) + [Spacer(1, 16)]

        offer, pos = neg.get("offer_strategy") or {}, neg.get("negotiation_position") or {}
        tl = neg.get("timeline") or {}
        left = [Paragraph("How to negotiate", H2)] + bullets([t(x) for x in neg.get("tactics") or []])
        if pos.get("strength"):
            left.insert(1, Paragraph(f"Your position is {t(pos['strength']).lower()}.", STRONG))
        elif pos.get("basis"):
            left.append(Paragraph(t(pos["basis"]), NOTE))
        right = []
        steps = [("First contact", tl.get("initial_contact")), ("First offer", tl.get("first_offer")),
                 ("Close within", tl.get("negotiation_window"))]
        steps = [(n, v) for n, v in steps if v]
        if steps:
            right += [Paragraph("When", H2), ruled([[Paragraph(n, SOFT), Paragraph(t(v), RIGHT)] for n, v in steps],
                                                   [HALF * 0.45, HALF * 0.55])]
        if offer.get("basis"):
            right += [Spacer(1, 8), Paragraph(t(offer["basis"]), SMALL)]
        if len(left) > 1 or right:
            el.append(KeepTogether([columns(left, right or [Spacer(1, 1)])]))
        return el

    # ------------------------------------------------------------ page 5

    def _risk_and_limits(self, report: Dict[str, Any]) -> list:
        risk = report.get("risk_assessment") or {}
        el = [Paragraph("Risks and limits", H1)]
        factors = risk.get("risk_factors") or {}
        rows = [(n.replace("_risk", "").replace("_", " ").replace("age related", "age").capitalize(),
                 r.get("score"), r.get("level")) for n, r in factors.items() if isinstance(r, dict)]
        rows.sort(key=lambda r: -(r[1] if is_num(r[1]) else -1))
        level, score = risk.get("overall_risk_level"), risk.get("risk_score")
        if level and is_num(score):
            assessed = sum(1 for r in rows if is_num(r[1]))
            el.append(Paragraph(f"Overall risk is <b>{t(level).lower()}</b>, {round(score)} of 100, averaged over "
                                f"{assessed} of {len(rows)} risks. These are weighted flags, not probabilities.", SOFT))
        elif risk:
            el.append(Paragraph(t(risk.get("risk_basis") or "No risk could be assessed from this source."), SOFT))
        if rows:
            el += [Spacer(1, 10), RiskRows(rows), Spacer(1, 4)]
            package = (factors.get("financial_risk") or {}).get("basis")
            if package and is_num((factors.get("financial_risk") or {}).get("score")):
                el.append(Paragraph("Financial: " + t(package)[:1].lower() + t(package)[1:], SMALL))
        plan = [t(m) for m in risk.get("mitigation_plan") or []]
        if plan:
            el += [Spacer(1, 8), Paragraph("How to reduce it", H2)] + bullets(plan)
        el.append(Spacer(1, 18))

        phys = report.get("physical_profile") or {}
        gaps: List[Tuple[str, str]] = []
        for name, r in factors.items():
            # A basis on a scored risk can be a plain fact about it. Only the
            # ones that say something is missing belong among the limits.
            if isinstance(r, dict) and r.get("basis") and (
                    not is_num(r.get("score")) or name != "financial_risk"):
                gaps.append((f"{name.replace('_risk', '').replace('_', ' ').replace('age related', 'age').capitalize()} risk", r["basis"]))
        if phys and not phys.get("athletic_scores"):
            gaps.append(("Athletic profile", phys.get("athletic_scores_basis")
                         or "This source carries no tracking data (distance, sprints, speed)."))
        if phys and not (report.get("spatial_profile") or {}).get("touch_zones"):
            gaps.append(("Where he plays", "This source carries no event coordinates for him, so no pitch map is drawn."))
        age = phys.get("physical_age_analysis") or {}
        if age and not age.get("development_stage"):
            gaps.append(("Age", age.get("basis") or "No date of birth is recorded, so nothing here depends on his age."))
        notes = [n for n in report.get("source_notes") or []
                 if not (n.startswith("Age is not") and any(g[0] == "Age" for g in gaps))]
        if notes:
            gaps.append(("This source", " ".join(notes)))
        if gaps:
            el.append(Paragraph("Limits of this report", H2))
            el.append(ruled([[Paragraph(t(a), _style("ga", BOLD, 8.8, 12.4)), Paragraph(t(b), SMALL)] for a, b in gaps],
                            [104, WIDTH - 104], 3.5))
            el.append(Spacer(1, 14))

        method = [
            [Paragraph("Measured", _style("m1", BOLD, 8.8, 12.4)),
             Paragraph("Rates per 90, match ratings, the performance index and percentiles, from match events.", SMALL)],
            [Paragraph("Estimated", _style("m2", BOLD, 8.8, 12.4, FLAG)),
             Paragraph("His value when no club supplies one, and everything that rests on it.", SMALL)],
            [Paragraph("Decided", _style("m3", BOLD, 8.8, 12.4)),
             Paragraph("Club styles, expected level, league strength and market levels, set by judgement in advance.", SMALL)],
        ]
        el.append(KeepTogether([
            Paragraph("Where each figure comes from", H2), ruled(method, [104, WIDTH - 104], 3.5), Spacer(1, 8),
            Paragraph("Kumü has not been tested against completed transfers. A high fit is a judgement, not a forecast "
                      "that the signing will work.", _style("last", BOLD, 9.4, 13.5))]))
        return el

    # -------------------------------------------------------------- the pages

    def _identity(self, report: Dict[str, Any]) -> Dict[str, Any]:
        meta = report.get("report_metadata") or {}
        pos = meta.get("position") or ((report.get("tactical_analysis") or {}).get("tactical_flexibility") or {}).get("primary_position")
        age = meta.get("age") or ((report.get("physical_profile") or {}).get("physical_age_analysis") or {}).get("current_age")
        bits = [str(b) for b in (pos, meta.get("current_team"), f"age {age}" if is_num(age) else None) if b]
        return {"player": str(meta.get("player_name") or "Unnamed player"),
                "club": str(meta.get("team_name") or "the club"),
                "date": human_date(meta.get("generated_date")), "bits": ", ".join(bits)}

    @staticmethod
    def _mark(c: Canvas, x: float, y: float, ink, ground):
        """The interface's mark: a pitch from above with one player on it."""
        c.setStrokeColor(ink)
        c.setLineWidth(1.1)
        c.roundRect(x, y, 24, 15, 1.8, stroke=1, fill=0)
        c.line(x + 12, y, x + 12, y + 15)
        c.setFillColor(ground)
        c.circle(x + 12, y + 7.5, 3.4, stroke=1, fill=1)
        c.setFillColor(colors.HexColor("#F08C4A"))
        c.circle(x + 18.4, y + 9.9, 2, stroke=0, fill=1)

    def generate_pdf(self, report_data: Dict[str, Any]) -> BytesIO:
        """Generate a PDF from scouting report data, as an in-memory file."""
        who = self._identity(report_data)
        provider = provider_name((report_data.get("basis") or {}).get("provider"))

        def footer(c: Canvas):
            c.setFont(NARROW, 8.5)
            c.setFillColor(FAINT)
            c.drawString(MARGIN, 26, clip(f"Kumü   {who['player']} for {who['club']}, {who['date']}", NARROW, 8.5, WIDTH - 70))

        def opening(c: Canvas, _doc):
            c.setFillColor(NIGHT)
            c.rect(0, PAGE_H - BAND, PAGE_W, BAND, stroke=0, fill=1)
            y = PAGE_H - 44
            self._mark(c, MARGIN, y - 3, SAND, NIGHT)
            c.setFillColor(SAND)
            c.setFont(WIDE, 13)
            c.drawString(MARGIN + 32, y, "Kümü")
            c.setFillColor(SAND_MUTED)
            c.setFont(TEXT, 9.5)
            c.drawRightString(PAGE_W - MARGIN, y, f"Scouting report, {who['date']}" if who["date"] else "Scouting report")
            size = fit_font(who["player"], WIDE, 36, WIDTH)
            c.setFillColor(SAND)
            c.setFont(WIDE, size)
            c.drawString(MARGIN, PAGE_H - 114, clip(who["player"], WIDE, size, WIDTH))
            c.setFont(TEXT, 12)
            line = f"Assessed for {who['club']}"
            c.drawString(MARGIN, PAGE_H - 140, clip(line, TEXT, 12, WIDTH))
            c.setFillColor(SAND_MUTED)
            c.setFont(TEXT, 9.5)
            sub = ". ".join(x for x in (who["bits"], f"Match data from {provider}" if provider else "") if x)
            c.drawString(MARGIN, PAGE_H - 158, clip(sub, TEXT, 9.5, WIDTH))
            footer(c)

        def inside(c: Canvas, _doc):
            self._mark(c, PAGE_W - MARGIN - 24, PAGE_H - 45, FAINT, colors.white)
            footer(c)

        buffer = BytesIO()
        doc = BaseDocTemplate(
            buffer, pagesize=A4, title=f"{who['player']} for {who['club']}", author="Kümü",
            subject="Scouting report", leftMargin=MARGIN, rightMargin=MARGIN)
        pad = dict(leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)
        doc.addPageTemplates([
            PageTemplate("opening", [Frame(MARGIN, 48, WIDTH, PAGE_H - BAND - 48 - 26, **pad)], onPage=opening),
            PageTemplate("inside", [Frame(MARGIN, 48, WIDTH, FRAME_H, **pad)], onPage=inside),
        ])

        story: list = [NextPageTemplate("inside")]
        story += self._generate_executive_summary(report_data.get("executive_summary") or {}, report_data)
        story.append(PageBreak())
        # After the first page a chapter starts where the last one ended if a
        # meaningful part of it fits there, and on a new page if not. A player
        # with no pitch map would otherwise leave most of a sheet blank.
        mapped = bool((report_data.get("spatial_profile") or {}).get("touch_zones"))
        first = True
        for keys, room, build in (
            (("statistical_overview", "comparison_analysis"), 400, self._performance),
            (("tactical_analysis",), 560 if mapped else 230, self._fit),
            (("market_analysis", "negotiation_strategy"), 330, self._money),
            # The closing page is read as one list, so it is never split when
            # it can be whole.
            (None, None, self._risk_and_limits),
        ):
            if keys and not any(report_data.get(k) for k in keys):
                continue
            section = build(report_data)
            if not first:
                whole = min(FRAME_H, measure(section) + 2)
                room = whole if room is None else min(room, whole)
                story += [Spacer(1, 26), CondPageBreak(room)]
            first = False
            story += section
        doc.build(story, canvasmaker=_CountedCanvas)
        buffer.seek(0)
        return buffer
