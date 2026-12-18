"""Comment, prospect, follow-up, quote and payment on the React application, connectors fake.

    uv run pytest e2e

Starts the disposable stack (Docker) and a build of the front, and removes both at the end.
"""

import os
import re
import subprocess
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest
from playwright.sync_api import Locator, Page, expect, sync_playwright
from playwright.sync_api import TimeoutError as NotShown
from stack import API_URL, compose, signed, sql

FRONTEND = Path(__file__).parents[1] / "frontend"
FRONT_URL = "http://localhost:4173"
PHONE = "620000001"
VISITOR = "Mariama Diallo"
TIMEOUT_SECONDS = 60


def wait_for(found: Callable[[], Any]) -> Any:
    deadline = time.monotonic() + TIMEOUT_SECONDS
    while not (result := found()):
        assert time.monotonic() < deadline, "timed out"
        time.sleep(1)
    return result


def is_up(url: str) -> bool:
    try:
        return httpx.get(url).is_success
    except httpx.TransportError:
        return False


@pytest.fixture(scope="module")
def stack() -> Iterator[None]:
    compose("down", "-v")
    try:
        # E2E_NO_BUILD reuses the image already there, when it cannot be rebuilt.
        build = [] if os.getenv("E2E_NO_BUILD") else ["--build"]
        compose("up", "-d", "--wait", *build)
        wait_for(lambda: is_up(f"{API_URL}/api/v1/health"))
        yield
    finally:
        compose("down", "-v")


@pytest.fixture(scope="module")
def front() -> Iterator[None]:
    vite = ["node", "node_modules/vite/bin/vite.js"]
    environment = os.environ | {"API_PROXY": API_URL}
    subprocess.run([*vite, "build"], cwd=FRONTEND, check=True, env=environment)
    server = subprocess.Popen(
        [*vite, "preview", "--port", "4173", "--strictPort"], cwd=FRONTEND, env=environment
    )
    try:
        wait_for(lambda: is_up(FRONT_URL))
        yield
    finally:
        server.terminate()
        server.wait()


@pytest.fixture
def page(stack: None, front: None) -> Iterator[Page]:
    with sync_playwright() as playwright:
        # An installed browser (chrome, msedge) spares the download of Playwright's own.
        browser = playwright.chromium.launch(channel=os.getenv("E2E_BROWSER_CHANNEL"))
        page = browser.new_page(base_url=FRONT_URL, locale="fr-FR")
        page.set_default_timeout(TIMEOUT_SECONDS * 1000)
        yield page
        browser.close()


def deliver(entry: dict[str, Any]) -> None:
    body, headers = signed("page", {"id": "fake-page", "time": time.time_ns()} | entry)
    httpx.post(f"{FRONT_URL}/webhooks/meta", content=body, headers=headers).raise_for_status()


def shown(page: Page, path: str, element: Locator) -> Locator:
    """The worker acts in the background: the screen is read again until it shows the element."""

    def visible() -> bool:
        page.goto(path)
        try:
            element.first.wait_for(timeout=3000)
        except NotShown:
            return False
        return True

    wait_for(visible)
    return element


def approve(page: Page, action: str, target: str = "") -> None:
    """Validate the pending request of this action, then wait until the worker has run it."""
    card = page.locator("article").filter(has_text=action).filter(has_text=target)
    shown(page, "/validations", card).get_by_role("button", name="Valider").click()
    done = page.locator("div.item").filter(has_text=action).filter(has_text="exécuté")
    shown(page, "/validations", done)


def log_in(page: Page) -> None:
    page.goto("/")
    page.get_by_label("Numéro de téléphone").fill(PHONE)
    page.get_by_role("button", name="Recevoir le code").click()
    pattern = re.compile(rf"\+224{PHONE}: login code (\d{{6}})")
    code = wait_for(lambda: pattern.search(compose("logs", "api")))
    page.get_by_label("Code reçu").fill(code[1])
    page.get_by_role("button", name="Se connecter").click()
    expect(page.get_by_role("button", name="Se déconnecter")).to_be_visible()


def test_from_a_comment_to_a_paid_quote(page: Page) -> None:
    log_in(page)
    page.goto("/reseaux")
    page.get_by_role("button", name="Connecter Facebook").click()
    expect(page.get_by_text("Compte connecté.")).to_be_visible()

    comment = {
        "item": "comment",
        "verb": "add",
        "comment_id": "comment-1",
        "from": {"id": "visitor-1", "name": VISITOR},
        "message": "C'est combien, un site pour ma boutique ?",
        "created_time": int(time.time()),
    }
    deliver({"changes": [{"field": "feed", "value": comment}]})
    approve(page, "Invitation en privé")
    shown(page, "/vente", page.get_by_role("cell", name=VISITOR))

    # The fake connector gives this private identifier to the author of the comment.
    message = {
        "sender": {"id": "fake-psid-comment-1"},
        "recipient": {"id": "fake-page"},
        "timestamp": int(time.time() * 1000),
        "message": {"mid": "message-1", "text": "Un site vitrine, 4 millions, ce mois-ci."},
    }
    deliver({"messaging": [message]})
    approve(page, "Réponse à un message")
    shown(page, "/vente", page.get_by_text("J+1"))

    # A day goes by, then the job of the worker that runs every 5 minutes.
    sql("UPDATE follow_up SET due_at = now() WHERE status = 'planned'")
    prepare = (
        "import asyncio; from app.core import followup_sending; "
        "asyncio.run(followup_sending.prepare_due())"
    )
    compose("exec", "-T", "worker", "python", "-c", prepare)
    approve(page, "Relance", "relance J+1")
    sent = page.get_by_role("listitem").filter(has_text=re.compile(r"J\+1.*envoyée"))
    shown(page, "/vente", sent)

    product = page.locator("option").filter(has_text="Site web vitrine")
    value = product.get_attribute("value")
    page.get_by_label("Produit", exact=True).select_option(value)
    page.get_by_role("button", name="Générer le devis").click()
    expect(page.get_by_text("Devis créé.")).to_be_visible()
    page.goto("/validations")
    pdf = page.get_by_role("link", name="Voir le devis (PDF)").get_attribute("href")
    assert page.request.get(pdf).body().startswith(b"%PDF")
    approve(page, "Envoi de devis")

    ask = page.get_by_role("button", name="Demander le paiement total")
    shown(page, "/vente", ask).click()
    expect(page.get_by_text("Le lien attend votre validation.")).to_be_visible()
    approve(page, "Lien de paiement")
    link = shown(page, "/vente", page.get_by_role("link", name="lien de paiement"))
    reference = link.get_attribute("href").rsplit("/", 1)[1]
    simulate = ("python", "-m", "app.scripts.simulate_djomy_payment", reference, "orange_money")
    compose("exec", "-T", "api", *simulate)

    approve(page, "Reçu de paiement")
    page.goto("/vente")
    expect(page.get_by_role("cell", name="Gagné")).to_be_visible()
    quote = page.get_by_role("listitem").filter(has_text=re.compile(r"D-\d{4}-0001"))
    expect(quote).to_contain_text(": payé")
