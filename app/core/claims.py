"""Deterministic check of what a draft promises, compared with the business profile.

It only knows the French wordings listed here: a claim written differently, or in
soussou, is not detected, and the human validation stays the real control.
"""

import re
import unicodedata
from decimal import Decimal

from app.schemas.social import BusinessProfile

AMOUNT = re.compile(r"(\d[\d\s.,]*)(?:GNF|FG\b|francs?\b)", re.IGNORECASE)
# A whole number of 4 digits or more, written without separator, followed by its currency.
PLAIN_AMOUNT = re.compile(
    r"(?<![\d.,+])(?<!\d[ \u00a0\u202f])(?P<digits>\d{4,})(?![.,]\d)"
    r"(?=\s*(?:GNF|FG\b|francs?\b))",
    re.IGNORECASE,
)
# "3,5 millions" or "350 mille".
SPOKEN_AMOUNT = re.compile(r"(\d+(?:[.,]\d+)?)\s*(milliard|million|mille)s?\b", re.IGNORECASE)
MULTIPLIERS = {"mille": 10**3, "million": 10**6, "milliard": 10**9}
# A large number is read as a price even without its currency.
BARE_AMOUNT = re.compile(r"\d{1,3}(?:[ \u00a0\u202f.]\d{3})+|\d{5,}")
# Words that are justified only when the profile applies them to the same thing.
QUALIFIERS = [
    re.compile(pattern) for pattern in (r"gratuit\w*|\bgratos\b", r"garanti\w*", r"\boffert\w*")
]
# Wordings that are justified only when the profile contains them.
PHRASES = [
    re.compile(pattern)
    for pattern in (
        r"sans\s*(?:engagement|frais|condition|risque|abonnement)s?",
        r"rembours\w*",
        r"\b(?:remise|reduction|rabais|promo|promotion|solde)s?\b",
        r"\bcadeaux?\b",
        r"\d+\s*%",
        r"(?:meilleur|petit)s?\s*prix|moins\s*chere?s?",
        r"prix\s*(?:imbattables?|casses?|bas|reduits?|speciaux|special)",
    )
]
PRICE = re.compile(r"\b(?:prix|tarifs?)\b")
LINKERS = set(
    "a aussi c ce de des du en entierement est et la le les notre nos reste sont "
    "tout totalement un une votre vos vraiment 100".split()
)


def _fold(text: str) -> str:
    """Lower case without accents, keeping the length so that positions still match."""
    return "".join(unicodedata.normalize("NFD", char)[0] for char in text).lower()


def amounts(text: str) -> set[str]:
    return {re.sub(r"\D", "", found) for found in AMOUNT.findall(text)}


def prices(text: str) -> set[int]:
    """Every figure that a reader would take for a price, in francs."""
    found = {
        int(Decimal(number.replace(",", ".")) * MULTIPLIERS[unit.lower()])
        for number, unit in SPOKEN_AMOUNT.findall(text)
    }
    rest = SPOKEN_AMOUNT.sub(" ", text)
    written = [*AMOUNT.findall(rest), *BARE_AMOUNT.findall(rest)]
    return found | {int(digits) for one in written if (digits := re.sub(r"\D", "", one))}


def format_amounts(text: str) -> str:
    """Groups the thousands of the plain amounts, such as "3500000 GNF" into "3 500 000 GNF"."""
    return PLAIN_AMOUNT.sub(lambda found: f"{int(found['digits']):,}".replace(",", "\u00a0"), text)


def _noun_before(folded: str, position: int) -> str:
    """The word a qualifier applies to, in the same clause."""
    clause = re.split(r"[.!?;:,()\n#]", folded[:position])[-1]
    words = [word for word in re.findall(r"[a-z0-9]+", clause) if word not in LINKERS]
    return words[-1].rstrip("s") if words else ""


def _qualifier_spans(folded: str, known: str) -> list[tuple[int, int]]:
    spans = []
    for pattern in QUALIFIERS:
        allowed = {_noun_before(known, found.start()) for found in pattern.finditer(known)}
        spans += [
            found.span()
            for found in pattern.finditer(folded)
            if _noun_before(folded, found.start()) not in allowed
        ]
    return spans


def _phrase_spans(folded: str, known: str) -> list[tuple[int, int]]:
    compact = re.sub(r"\s+", "", known)
    return [
        found.span()
        for pattern in PHRASES
        for found in pattern.finditer(folded)
        if re.sub(r"\s+", "", found.group()) not in compact
    ]


def _unjustified(text: str, source: str) -> list[str]:
    folded, known = _fold(text), _fold(source)
    spans = _qualifier_spans(folded, known) + _phrase_spans(folded, known)
    if not PRICE.search(known) and not amounts(source):
        spans += [found.span() for found in PRICE.finditer(folded)]
    spans += [
        found.span() for found in AMOUNT.finditer(text) if amounts(found.group()) - amounts(source)
    ]
    return [text[start:end].strip() for start, end in sorted(spans)]


def find_claims(profile: BusinessProfile, *texts: str) -> list[str]:
    """Excerpts of the texts that the profile does not justify, without duplicates."""
    # What the profile forbids cannot justify a claim.
    source = "\n".join(profile.model_dump(exclude={"forbidden_topics"}).values())
    # "#SansEngagement" must be read as two words.
    readable = (re.sub(r"(?<=[a-zàâçéèêîôû])(?=[A-ZÉ])", " ", text) for text in texts)
    return list(dict.fromkeys(claim for text in readable for claim in _unjustified(text, source)))
