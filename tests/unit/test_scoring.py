from app.core.scoring import score_lead


def test_score_grows_with_what_is_known() -> None:
    newcomer = score_lead("facebook", 1, None, None)
    interested = score_lead("facebook", 3, 2_000_000, "later")
    ready = score_lead("whatsapp", 5, 2_000_000, "now")

    assert (newcomer.value, newcomer.temperature) == (16, "cold")
    assert (interested.value, interested.temperature) == (54, "warm")
    assert (ready.value, ready.temperature) == (88, "hot")
    assert ready.factors == {"interactions": 1.75, "budget": 1.1, "timeline": 0.9, "source": 0.4}
