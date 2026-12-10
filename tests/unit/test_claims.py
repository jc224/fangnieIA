import pytest

from app.core.claims import find_claims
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
