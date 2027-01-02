"""Analysis PDF (feature 20): a deal and its structured analysis, built on demand.

No database access here: the route loads the deal, analysis and photo bytes and passes them in.
All deal and analysis text is escaped before it reaches a Paragraph, so agent text can never
inject ReportLab markup or images.
"""
import io
import logging
from datetime import datetime
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.lib.utils import ImageReader
from reportlab.platypus import (
    Image,
    KeepTogether,
    ListFlowable,
    ListItem,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.deals import PERMITTED_DEVELOPMENT
from app.models import Deal
from app.schemas import AnalysisRow, AnalysisScenario, DealAnalysis

logger = logging.getLogger(__name__)

# The backend keeps only slugs; these display names match the frontend's labels.
PROPERTY_TYPE_NAMES = {
    "consented-sites": "Consented Sites",
    "permitted-development": "Permitted Development",
    "short-leases": "Short Leases",
    "residential-blocks": "Residential Blocks",
}
PD_SUBTYPE_NAMES = {
    "shops-with-uppers": "Shops with uppers",
    "office-blocks": "Office blocks",
    "other-class-e": "Other Class E",
}
PHOTO_MAX_HEIGHT = 8 * cm

_base = getSampleStyleSheet()
BODY = ParagraphStyle("Body", parent=_base["BodyText"], fontName="Helvetica", fontSize=10, leading=14)
SMALL = ParagraphStyle("Small", parent=BODY, fontSize=8, leading=10)
SMALL_BOLD = ParagraphStyle("SmallBold", parent=SMALL, fontName="Helvetica-Bold")
BRAND = ParagraphStyle("Brand", parent=BODY, fontName="Helvetica-Bold", textColor=colors.HexColor("#0f766e"))
TITLE = ParagraphStyle("Title", parent=_base["Title"], fontName="Helvetica-Bold", fontSize=18, leading=22, alignment=0)
H2 = ParagraphStyle("H2", parent=_base["Heading2"], fontName="Helvetica-Bold", fontSize=14, leading=18, spaceBefore=12)
H3 = ParagraphStyle("H3", parent=_base["Heading3"], fontName="Helvetica-Bold", fontSize=11, leading=14, spaceBefore=8)
MUTED = ParagraphStyle("Muted", parent=BODY, textColor=colors.HexColor("#475569"))

GRID = TableStyle(
    [
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]
)


def _text(value: str, style: ParagraphStyle = BODY) -> Paragraph:
    """Escape analyst/deal text, keeping line breaks."""
    return Paragraph(escape(value).replace("\n", "<br/>"), style)


def _cell(value: str, style: ParagraphStyle) -> Paragraph:
    """Table cells collapse whitespace: ReportLab can't split a row taller than a page (F-34)."""
    return Paragraph(escape(" ".join(value.split())), style)


def _price(pence: int) -> str:
    pounds, rem = divmod(pence, 100)
    return f"£{pounds:,}" + (f".{rem:02d}" if rem else "")


def _types(deal: Deal) -> str:
    names = []
    for tag in deal.property_type_tags:
        name = PROPERTY_TYPE_NAMES.get(tag, tag)
        if tag == PERMITTED_DEVELOPMENT and deal.pd_subtype:
            name += f" · {PD_SUBTYPE_NAMES.get(deal.pd_subtype, deal.pd_subtype)}"
        names.append(name)
    return ", ".join(names)


def _photo(photo: tuple[bytes, str] | None, width: float) -> Image | None:
    if photo is None:
        return None
    data, content_type = photo
    try:
        reader = ImageReader(io.BytesIO(data))
        w, h = reader.getSize()
        scale = min(width / w, PHOTO_MAX_HEIGHT / h, 1.0) if w and h else 0
        if not scale:
            raise ValueError("empty image")
        return Image(io.BytesIO(data), width=w * scale, height=h * scale, hAlign="LEFT")
    except Exception:  # noqa: BLE001 - any unreadable photo is skipped, never fatal
        logger.warning("Skipping unreadable %s photo in analysis PDF", content_type)
        return None


def _rows_table(rows: list[AnalysisRow], width: float) -> Table:
    table = Table(
        [[_cell(row.label, SMALL), _cell(row.value, SMALL_BOLD)] for row in rows],
        colWidths=[width * 0.6, width * 0.4],
    )
    table.setStyle(GRID)
    return table


def _bullets(items: list[str]) -> ListFlowable:
    return ListFlowable(
        [ListItem(_text(item), leftIndent=12) for item in items], bulletType="bullet", start="•", leftIndent=12
    )


def _scenario(scenario: AnalysisScenario, width: float) -> list:
    parts: list = [_text(scenario.name, H2)]
    if scenario.summary:
        parts.append(_text(scenario.summary))
    if scenario.metrics:
        parts += [_text("Key metrics", H3), _rows_table(scenario.metrics, width)]
    if scenario.inputs:
        parts += [_text("Inputs", H3), _rows_table(scenario.inputs, width)]
    for heading, prose in (
        ("Narrative", scenario.narrative),
        ("Exit logic", scenario.exit_logic),
        ("Methodology", scenario.methodology),
    ):
        if prose:
            parts += [_text(heading, H3), _text(prose)]
    if scenario.assumptions:
        parts += [_text("Assumptions", H3), _bullets(scenario.assumptions)]
    if scenario.risks:
        parts += [_text("Risks", H3), _bullets(scenario.risks)]
    if scenario.comps is not None and scenario.comps.rows:
        comps = scenario.comps
        column = width / len(comps.columns)
        table = Table(
            [[_cell(c, SMALL_BOLD) for c in comps.columns]] + [[_cell(cell, SMALL) for cell in row] for row in comps.rows],
            colWidths=[column] * len(comps.columns),
            repeatRows=1,
        )
        table.setStyle(GRID)
        table.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f1f5f9"))]))
        parts += [_text("Comparables", H3), table]
    return parts


def build_analysis_pdf(
    deal: Deal, analysis: DealAnalysis, photo: tuple[bytes, str] | None, generated_at: datetime
) -> bytes:
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=2 * cm,
        rightMargin=2 * cm,
        topMargin=2 * cm,
        bottomMargin=2 * cm,
        title="Deal analysis",
        author="Deal Marketplace",
    )
    width = doc.width
    yield_text = f"Yield {deal.yield_pct}%" if deal.yield_pct is not None else "Yield not provided"
    story: list = [
        _text("Deal Marketplace", BRAND),
        _text(deal.title, TITLE),
        _text(f"{deal.outcode} · {_types(deal)}", MUTED),
        _text(f"Asking price {_price(deal.price_pence)} · {yield_text}", MUTED),
        Spacer(1, 8),
    ]
    image = _photo(photo, width)
    if image is not None:
        story += [image, Spacer(1, 8)]
    if deal.analysis_summary:
        story += [_text("Analysis summary", H3), _text(deal.analysis_summary)]
    for scenario in analysis.scenarios:
        parts = _scenario(scenario, width)
        story += [KeepTogether(parts[:2]), *parts[2:]]
    if analysis.notes:
        story += [_text("Notes", H2), _text(analysis.notes)]
    story += [Spacer(1, 12), _text(f"Generated {generated_at:%d %b %Y}", MUTED)]
    doc.build(story)
    return buffer.getvalue()
