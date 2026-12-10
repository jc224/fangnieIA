"""Content of the PDF, and its real rendering where the system libraries are installed."""

from datetime import date

import pytest

from app.core import quote_pdf
from app.core.claims import prices
from app.core.errors import PdfUnavailable
from app.models import Quote, QuoteLine
from app.schemas.sales import QuoteSettings


def _html(customer: str) -> str:
    quote = Quote(
        number="D-2026-0001",
        customer_name=customer,
        total_gnf=12_000_000,
        deposit_gnf=6_000_000,
        valid_until=date(2026, 12, 25),
    )
    line = QuoteLine(
        label="Application <mobile>",
        unit="forfait",
        quantity=1,
        unit_price_gnf=12_000_000,
        line_total_gnf=12_000_000,
        price_is_minimum=True,
    )
    settings = QuoteSettings(issuer_name="JeunesCodeurs")
    return quote_pdf.build_html(settings, quote, [line], date(2026, 12, 10))


def test_what_comes_from_people_is_escaped() -> None:
    html = _html('<img src="file:///etc/passwd">')

    assert "<img" not in html and "&lt;img" in html
    assert "Application &lt;mobile&gt;" in html
    assert "prix à partir de" in html and "25/12/2026" in html


def test_the_pdf_is_rendered() -> None:
    try:
        content = quote_pdf.render(_html("Client"))
    except PdfUnavailable:
        pytest.skip("WeasyPrint system libraries are not installed")
    assert content.startswith(b"%PDF")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("3 500 000 GNF", {3_500_000}),
        ("à 3,5 millions", {3_500_000}),
        ("350 mille francs", {350_000}),
        ("500 FG, soit 12000000", {500, 12_000_000}),
        ("Ouvert de 9 h à 18 h en 2026, 100 % en 3 jours", set()),
    ],
)
def test_prices_are_read_in_their_usual_writings(text: str, expected: set[int]) -> None:
    assert prices(text) == expected
