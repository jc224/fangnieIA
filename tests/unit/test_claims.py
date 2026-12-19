import pytest

from app.core.claims import find_claims, format_amounts, prices
from app.schemas.social import BusinessProfile

PROFILE = BusinessProfile(
    activity="Agence digitale",
    offer="Abonnement Pro à 350 000 GNF par mois, démo gratuite sur demande",
    forbidden_topics="Pas de remise",
)


@pytest.mark.parametrize(
    ("text", "claims"),
    [
        ("Une démo gratuite ... sans engagement de notre part", ["sans engagement"]),
        ("Réservez votre démo gratuite. Nos démos sont gratuites.", []),
        ("La livraison gratuite et l'essai gratuit", ["gratuite", "gratuit"]),
        ("Gratuit pour tous", ["Gratuit"]),
        ("Résultat garanti ou remboursé", ["garanti", "remboursé"]),
        ("Profitez de -20 % de remise", ["20 %", "remise"]),
        ("Le meilleur prix à 99 000 GNF", ["meilleur prix", "99 000 GNF"]),
        ("Seulement 350 000 GNF, voir le prix", []),
        ("Installation offerte", ["offerte"]),
        ("#SansEngagement #DemoGratuite", ["Sans Engagement"]),
    ],
)
def test_only_unjustified_claims_are_reported(text: str, claims: list[str]) -> None:
    assert find_claims(PROFILE, text) == claims


def test_every_text_is_checked_and_a_claim_is_reported_once() -> None:
    texts = ("Texte", "Version soussou sans frais", "Écrivez-nous, c'est sans frais")

    assert find_claims(PROFILE, *texts) == ["sans frais"]


@pytest.mark.parametrize(
    ("text", "formatted"),
    [
        ("Le forfait est à 3500000 GNF.", "Le forfait est à 3\u00a0500\u00a0000 GNF."),
        ("1500 fg", "1\u00a0500 fg"),
        ("12000000 Francs par an", "12\u00a0000\u00a0000 Francs par an"),
        ("3 500 000 GNF", "3 500 000 GNF"),
        ("3\u00a0500\u00a0000 GNF", "3\u00a0500\u00a0000 GNF"),
        ("3.500.000 GNF", "3.500.000 GNF"),
        ("Appelez le 620000098 ou le +224620000098", "Appelez le 620000098 ou le +224620000098"),
        ("Le 19/12/2026, 250 GNF et 1500,50 GNF", "Le 19/12/2026, 250 GNF et 1500,50 GNF"),
        ("3500000 euros", "3500000 euros"),
    ],
)
def test_plain_amounts_are_grouped_and_the_rest_is_untouched(text: str, formatted: str) -> None:
    assert format_amounts(text) == formatted
    assert prices(format_amounts(text)) == prices(text)
