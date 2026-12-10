"""PDF of a quote, in the colour of the company. Every value is escaped."""

from collections.abc import Sequence
from datetime import date
from html import escape

from app.core.errors import PdfUnavailable
from app.models import Quote, QuoteLine
from app.schemas.sales import QuoteSettings

STYLE = """
@page { size: A4; margin: 18mm; }
body { font: 10pt/1.5 "DejaVu Sans", sans-serif; color: #17140f; }
header { border-bottom: 4px solid COLOR; padding-bottom: 8px; }
h1 { font-size: 20pt; margin: 0; }
h2 { font-size: 14pt; margin: 24px 0 4px; }
table { width: 100%; border-collapse: collapse; margin-top: 16px; }
th { text-align: left; border-bottom: 2px solid COLOR; padding: 6px 4px; }
td { border-bottom: 1px solid #ddd; padding: 6px 4px; vertical-align: top; }
.num { text-align: right; white-space: nowrap; }
.total td { font-weight: bold; border-bottom: none; }
.small { color: #666; font-size: 9pt; }
"""


def format_gnf(value: int) -> str:
    return f"{value:,}".replace(",", "\u00a0") + "\u00a0GNF"


def format_date(value: date) -> str:
    return value.strftime("%d/%m/%Y")


def _line(line: QuoteLine) -> str:
    unit = escape(line.unit)
    if line.price_is_minimum:
        unit += " (prix à partir de)"
    return (
        f"<tr><td>{escape(line.label)}<div class='small'>{unit}</div></td>"
        f"<td class='num'>{line.quantity}</td>"
        f"<td class='num'>{format_gnf(line.unit_price_gnf)}</td>"
        f"<td class='num'>{format_gnf(line.line_total_gnf)}</td></tr>"
    )


def _total(label: str, value: int) -> str:
    amount = f"<td class='num'>{format_gnf(value)}</td>"
    return f"<tr class='total'><td colspan='3'>{label}</td>{amount}</tr>"


def build_html(
    settings: QuoteSettings, quote: Quote, lines: Sequence[QuoteLine], issued_on: date
) -> str:
    totals = _total("Total", quote.total_gnf)
    if quote.deposit_gnf:
        label = f"Acompte à la commande ({settings.deposit_percent} %)"
        totals += _total(label, quote.deposit_gnf)
        totals += _total("Solde", quote.total_gnf - quote.deposit_gnf)
    note = ""
    if any(line.price_is_minimum for line in lines):
        note = "<p>Les prix « à partir de » sont confirmés après étude du besoin.</p>"
    return (
        "<!doctype html><html lang='fr'><head><meta charset='utf-8'>"
        f"<style>{STYLE.replace('COLOR', settings.color)}</style></head><body>"
        f"<header><h1>{escape(settings.issuer_name)}</h1>"
        f"<div>{escape(settings.issuer_address)}</div></header>"
        f"<h2>Devis {escape(quote.number)}</h2>"
        f"<div>Date : {format_date(issued_on)}</div>"
        f"<div>Client : {escape(quote.customer_name)}</div>"
        "<table><thead><tr><th>Désignation</th><th class='num'>Qté</th>"
        "<th class='num'>Prix unitaire</th><th class='num'>Montant</th></tr></thead>"
        f"<tbody>{''.join(map(_line, lines))}{totals}</tbody></table>{note}"
        f"<p>Devis valable jusqu'au {format_date(quote.valid_until)}.</p>"
        "</body></html>"
    )


def render(html: str) -> bytes:
    """Imported here: WeasyPrint needs system libraries that a workstation may lack."""
    try:
        from weasyprint import HTML
    except (ImportError, OSError) as failure:
        raise PdfUnavailable from failure
    content: bytes = HTML(string=html).write_pdf()
    return content
