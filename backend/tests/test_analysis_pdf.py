"""Feature 20: the analysis PDF builder (no database)."""
import io
import re
from datetime import datetime, timezone
from decimal import Decimal

import pytest
from PIL import Image as PILImage

from app.analysis_pdf import build_analysis_pdf
from app.models import Deal
from app.schemas import DealAnalysis

WHEN = datetime(2027, 1, 2, 10, 0, tzinfo=timezone.utc)


def deal(**overrides: object) -> Deal:
    fields = {
        "title": "7-11 North Street, Exeter",
        "price_pence": 75_000_000,
        "yield_pct": Decimal("6.25"),
        "property_type_tags": ["permitted-development", "consented-sites"],
        "pd_subtype": "shops-with-uppers",
        "outcode": "EX4",
        "analysis_summary": "Four freeholds.\nConsent for 19 flats.",
    }
    fields.update(overrides)
    return Deal(**fields)


def analysis(**scenario_overrides: object) -> DealAnalysis:
    scenario = {
        "name": "Develop and keep",
        "summary": "Keep the flats.",
        "metrics": [{"label": "Total net cost", "value": "£2.77m"}],
        "inputs": [{"label": "Build cost", "value": "14,539 sq ft × £170"}],
        "assumptions": ["Shops sell for £450k"],
        "risks": ["GIA not yet known"],
        "comps": {"columns": ["Address", "Date", "Price"], "rows": [["29 The Mint", "27 Feb 2026", "£247,500"]] * 20},
        "narrative": "Strong rental demand — EX4.\n\nShops let quickly.",
        "exit_logic": "Refinance at 75% LTV.",
        "methodology": "Land Registry comparables.",
    }
    scenario.update(scenario_overrides)
    return DealAnalysis.model_validate(
        {"scenarios": [scenario, {"name": "Refurb and sell", "metrics": [{"label": "GDV", "value": "£4.6m"}]}],
         "notes": "Figures are indicative."}
    )


def pages(pdf: bytes) -> int:
    return len(re.findall(rb"/Type\s*/Page[^s]", pdf))


def image(fmt: str) -> bytes:
    out = io.BytesIO()
    PILImage.new("RGB", (800, 600), (20, 120, 110)).save(out, fmt)
    return out.getvalue()


def test_minimal_analysis() -> None:
    minimal = DealAnalysis.model_validate({"scenarios": [{"name": "Only"}]})
    pdf = build_analysis_pdf(deal(yield_pct=None, analysis_summary="", pd_subtype=None,
                                  property_type_tags=["short-leases"]), minimal, None, WHEN)
    assert pdf.startswith(b"%PDF-")


def test_full_analysis() -> None:
    pdf = build_analysis_pdf(deal(), analysis(), None, WHEN)
    assert pdf.startswith(b"%PDF-")
    assert pages(pdf) >= 1


def test_markup_in_text_is_escaped_not_interpreted() -> None:
    nasty = '<b>bold</b> & <para> <img src="x"/> </font><br/>'
    pdf = build_analysis_pdf(
        deal(title=nasty, analysis_summary=nasty, outcode="M1"),
        analysis(name=nasty, summary=nasty, narrative=nasty, assumptions=[nasty],
                 metrics=[{"label": nasty[:80], "value": nasty[:120]}],
                 comps={"columns": ["<i>x"], "rows": [[nasty[:200]]]}),
        None,
        WHEN,
    )
    assert pdf.startswith(b"%PDF-")


def test_long_prose_spans_pages() -> None:
    long = ("A long paragraph of analysis. " * 160)[:5000]
    pdf = build_analysis_pdf(deal(), analysis(narrative=long, exit_logic=long, methodology=long), None, WHEN)
    assert pdf.startswith(b"%PDF-")
    assert pages(pdf) >= 3


@pytest.mark.parametrize(("fmt", "content_type"), [("JPEG", "image/jpeg"), ("PNG", "image/png"), ("WEBP", "image/webp")])
def test_photo_formats(fmt: str, content_type: str) -> None:
    without = build_analysis_pdf(deal(), analysis(), None, WHEN)
    with_photo = build_analysis_pdf(deal(), analysis(), (image(fmt), content_type), WHEN)
    assert with_photo.startswith(b"%PDF-")
    assert len(with_photo) > len(without)
    assert b"/Subtype /Image" in with_photo


def test_corrupt_photo_is_skipped() -> None:
    pdf = build_analysis_pdf(deal(), analysis(), (b"not an image", "image/png"), WHEN)
    assert pdf.startswith(b"%PDF-")
    assert b"/Subtype /Image" not in pdf


def test_newline_heavy_table_cells_still_build() -> None:
    """F-34: a table row taller than a page used to raise LayoutError."""
    # Newlines between characters survive the schema's end-stripping; each sits at its field's limit.
    tall_value = "x\n" * 60  # 120 chars
    tall_cell = "x\n" * 100  # 200 chars
    heavy = analysis(
        metrics=[{"label": "x\n" * 40, "value": tall_value}],
        inputs=[{"label": "Build cost", "value": tall_value}],
        comps={"columns": ["x\n" * 20, "D"], "rows": [[tall_cell, tall_cell]] * 50},
    )
    assert heavy.scenarios[0].metrics[0].value.count("\n") == 59
    pdf = build_analysis_pdf(deal(), heavy, None, WHEN)
    assert pdf.startswith(b"%PDF-")
