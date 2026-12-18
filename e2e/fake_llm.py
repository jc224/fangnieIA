"""A stand-in for the Claude Messages API: it calls the first tool with fixed answers."""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from uuid import uuid4

REPLY = "Bonjour, avec plaisir. Quel est votre budget ?"
ARGUMENTS: dict[str, dict[str, Any]] = {
    "classer_message": {"intent": "vente", "urgency": "normal", "confidence": 0.95},
    "proposer_reponse": {"text": "Bonjour, une personne de notre équipe vous répond."},
    "maj_qualification": {
        "need": "Un site web vitrine",
        "budget_gnf": 4_000_000,
        "timeline": "now",
        "decision_maker": True,
        "reply": REPLY,
    },
}


class Handler(BaseHTTPRequestHandler):
    def do_POST(self) -> None:
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        name = request["tools"][0]["name"]
        body = json.dumps(
            {
                "id": f"msg_{uuid4().hex}",
                "type": "message",
                "role": "assistant",
                "model": request["model"],
                "stop_reason": "tool_use",
                "stop_sequence": None,
                "content": [
                    {
                        "type": "tool_use",
                        "id": f"toolu_{uuid4().hex}",
                        "name": name,
                        "input": ARGUMENTS[name],
                    }
                ],
                "usage": {"input_tokens": 100, "output_tokens": 100},
            }
        ).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
