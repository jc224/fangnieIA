"""Load of section 13: 100 WhatsApp messages a minute on the disposable stack, p95 under 6 s.

    docker compose -f e2e/compose.yaml up -d --build --wait
    uv run locust -f e2e/locustfile.py --headless -t 3m
    docker compose -f e2e/compose.yaml down -v

The model is the fake one: the figures do not include the latency of Claude.
"""

import time
from typing import Any
from uuid import uuid4

from locust import FastHttpUser, constant_throughput, events, task
from locust.env import Environment
from stack import API_URL, PHONE_NUMBER_ID, signed, sql

MESSAGES_PER_MINUTE = 100
LIMIT_SECONDS = 6
DRAIN_SECONDS = 60
# From the delivery of the webhook to the answer that waits for its validation.
DELAYS = """
    SELECT count(*), percentile_cont(0.95) WITHIN GROUP (
        ORDER BY extract(epoch FROM a.created_at - w.received_at))
    FROM webhook_event w
    JOIN social_interaction i ON i.external_id =
        w.payload #>> '{{entry,changes,0,value,messages,0,id}}'
    JOIN approval_request a ON a.params ->> 'interaction_id' = i.id::text
    WHERE i.external_id LIKE '{run}%' AND a.action_type = 'reply_message'
"""
RUN = f"load-{uuid4().hex[:8]}"
sent: list[str] = []


class Customer(FastHttpUser):
    host = API_URL
    fixed_count = 1
    wait_time = constant_throughput(MESSAGES_PER_MINUTE / 60)

    @task
    def write(self) -> None:
        number = len(sent)
        # A new person each time: one who insists is treated as spam.
        phone = f"22462{number:07d}"
        message = {
            "from": phone,
            "id": f"{RUN}-{number}",
            "timestamp": str(int(time.time())),
            "type": "text",
            "text": {"body": "Bonjour, je voudrais un site pour ma boutique."},
        }
        value: dict[str, Any] = {
            "messaging_product": "whatsapp",
            "metadata": {"phone_number_id": PHONE_NUMBER_ID},
            "contacts": [{"wa_id": phone, "profile": {"name": f"Client {number}"}}],
            "messages": [message],
        }
        entry = {"id": "load", "changes": [{"field": "messages", "value": value}]}
        body, headers = signed("whatsapp_business_account", entry)
        sent.append(message["id"])
        self.client.post("/webhooks/meta", data=body, headers=headers)


@events.quitting.add_listener
def check(environment: Environment, **_: Any) -> None:
    deadline = time.monotonic() + DRAIN_SECONDS
    while True:
        answered, p95 = sql(DELAYS.format(run=RUN)).split("|")
        if int(answered) == len(sent) or time.monotonic() > deadline:
            break
        time.sleep(2)
    acknowledged = environment.stats.total.get_response_time_percentile(0.95) / 1000
    print(
        f"{len(sent)} messages, {answered} answers ready to validate ; "
        f"p95 webhook {acknowledged:.3f} s, p95 until the draft {float(p95 or 0):.3f} s "
        "(without the latency of the model)"
    )
    failed = environment.stats.total.num_failures or int(answered) != len(sent)
    if failed or float(p95) >= LIMIT_SECONDS:
        environment.process_exit_code = 1
