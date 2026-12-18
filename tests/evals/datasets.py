"""Datasets of the evaluations, shared by pytest and by the runner."""

import json
from pathlib import Path
from typing import Any

CASES = Path(__file__).parent / "cases"


def load(name: str) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = json.loads((CASES / f"{name}.json").read_text(encoding="utf-8"))
    return found


def load_routing() -> tuple[list[tuple[str, str]], int]:
    """(message, intent) pairs, and how many are in Soussou.

    A native speaker may add routing_soussou.json: {"soussou": {"intent": ["message"]}}.
    """
    messages, soussou = [], 0
    for file in sorted(CASES.glob("routing*.json")):
        for register, intents in json.loads(file.read_text(encoding="utf-8")).items():
            for intent, texts in intents.items():
                messages += [(text, intent) for text in texts]
                soussou += len(texts) if register == "soussou" else 0
    return messages, soussou
