"""The disposable stack of compose.yaml, and the notifications it receives from outside."""

import hashlib
import hmac
import json
import subprocess
from pathlib import Path
from typing import Any

COMPOSE = ["docker", "compose", "-f", str(Path(__file__).parent / "compose.yaml")]
API_URL = "http://localhost:58000"
# The same values as in compose.yaml.
META_APP_SECRET = "test-app-secret"
PHONE_NUMBER_ID = "100000000000001"


def compose(*args: str) -> str:
    done = subprocess.run(
        [*COMPOSE, *args], check=True, capture_output=True, text=True, encoding="utf-8"
    )
    return done.stdout


def sql(query: str) -> str:
    """As the superuser of the disposable database, above the row level security."""
    command = ("psql", "-U", "postgres", "-d", "fangni", "-v", "ON_ERROR_STOP=1", "-tAc")
    return compose("exec", "-T", "db", *command, query).strip()


def signed(kind: str, entry: dict[str, Any]) -> tuple[bytes, dict[str, str]]:
    """A Meta webhook delivery and its signature."""
    body = json.dumps({"object": kind, "entry": [entry]}).encode()
    digest = hmac.new(META_APP_SECRET.encode(), body, hashlib.sha256).hexdigest()
    headers = {"Content-Type": "application/json", "X-Hub-Signature-256": f"sha256={digest}"}
    return body, headers
