"""The SDK end to end against a REAL install of the service, every namespace once. Opt-in: skipped unless given

    SERPER_SDK_TEST_URL           the service, e.g. http://localhost:8061 (a local install)
    SERPER_SDK_TEST_ADMIN_TOKEN   its operator token: only to set up a user, app and key for the run
    SERPER_SDK_TEST_CALLBACK      where its webhooks go (default http://test-client:8010/webhooks/batches)

Run it only against an install whose serper.dev is a fake (a local stack answering from saved pages): it sends two
terms. "car rental Valletta" (2 pages, 1 place in the saved answers) and "car rental Mellieha" (12 places).

    SERPER_SDK_TEST_URL=… SERPER_SDK_TEST_ADMIN_TOKEN=… .venv/bin/pytest -q tests/test_against_a_service.py

The set-up (user, app, environment key) is plain HTTP here, not the SDK: setting an account up is the operator's
work and is not in the SDK. Each run makes a new user, so nothing collides with an earlier run.
"""
import os
import time
import uuid

import pytest
import requests

from serper_sdk import SerperService, SerperServiceError

URL = os.getenv("SERPER_SDK_TEST_URL")
ADMIN_TOKEN = os.getenv("SERPER_SDK_TEST_ADMIN_TOKEN")
CALLBACK = os.getenv("SERPER_SDK_TEST_CALLBACK", "http://test-client:8010/webhooks/batches")

pytestmark = pytest.mark.skipif(not (URL and ADMIN_TOKEN), reason="no service given (SERPER_SDK_TEST_URL)")

TERMS = {"valletta": "car rental Valletta", "mellieha": "car rental Mellieha"}


def post(path: str, headers: dict, body: dict) -> dict:
    answer = requests.post(f"{URL}{path}", headers=headers, json=body, timeout=20)
    assert answer.status_code in (200, 201), f"{path}: {answer.status_code} {answer.text}"
    return answer.json()


def set_up_an_account(run: str) -> tuple[str, str]:
    """A new user (operator), its app (made with "production"), and a key of that environment. Returns both keys."""
    made = post("/admin/users", {"ADMIN-TOKEN": ADMIN_TOKEN}, {"email": f"sdk-{run}@example.test", "name": "SDK test"})
    account_key = made["key"]["key"]
    account = {"Authorization": f"Bearer {account_key}"}
    app = post("/apps", account, {"name": f"sdk-app-{run}"})
    environment_key = post("/keys", account, {"name": "sdk", "environment_id": app["environments"][0]["id"]})["key"]
    return account_key, environment_key


def wait_until_finished(serper: SerperService, keys: list[str], seconds: int = 90) -> dict:
    deadline = time.time() + seconds
    while time.time() < deadline:
        works = {key: serper.works.by_key(key) for key in keys}
        if all(w and w["state"] in ("done", "failed") for w in works.values()):
            return works
        time.sleep(1)
    raise AssertionError(f"not finished after {seconds}s: { {k: (w or {}).get('state') for k, w in works.items()} }")


def test_every_namespace_against_the_service():
    run = uuid.uuid4().hex[:8]
    account_key, environment_key = set_up_an_account(run)
    assert SerperService(URL).health()

    # what the keys can see
    account = SerperService(URL, account_key)
    assert account.account.me()["key"]["scopes"] == ["*"]
    app = account.apps.list()[0]
    assert account.apps.get(app["id"])["id"] == app["id"]
    assert len(account.keys.list()) >= 2

    # the account key may not send terms; the environment key may
    item = lambda slug: {"key": f"term-{slug}-{run}:places:p1-5",
                         "input": {"q": TERMS[slug], "gl": "mt", "hl": "en", "location": "Malta"},
                         "metadata": {"term_id": slug, "run": run}}
    with pytest.raises(SerperServiceError) as refused:
        account.batches.create("places", [item("valletta")], "client-42", CALLBACK)
    assert refused.value.status == 403

    serper = SerperService(URL, environment_key)
    assert any(p["key"] == "serper.dev" for p in serper.providers.list())
    receipt = serper.batches.create("places", [item("valletta"), item("mellieha")], "client-42", CALLBACK,
                                    options={"pages": 5})
    assert receipt["refused"] == [] and receipt["works_total"] == 2

    # sent again while waiting or done: refused, not an error
    again = serper.batches.create("places", [item("valletta")], "client-42", CALLBACK)
    assert again["refused"][0]["reason"] == "already_submitted"

    works = wait_until_finished(serper, [item("valletta")["key"], item("mellieha")["key"]])
    valletta, mellieha = works[item("valletta")["key"]], works[item("mellieha")["key"]]
    assert valletta["state"] == "done" and valletta["metadata"] == {"term_id": "valletta", "run": run}
    assert valletta["result"]["pages_fetched"] == 2 and len(valletta["result"]["results"]) == 1
    assert len(mellieha["result"]["results"]) == 12

    # read back: one work in full (its pages), the batch, the works by metadata, page by page
    assert len(serper.works.get(valletta["work_id"])["parts"]) == 2
    batch = serper.batches.get(receipt["batch_id"], works=True)
    assert batch["state"] == "done" and len(batch["works"]) == 2
    assert [w["work_id"] for w in serper.works.list(metadata={"run": run, "term_id": "mellieha"})] == [mellieha["work_id"]]
    assert len(list(serper.works.iterate(metadata={"run": run}, limit=1))) == 2

    # usage: the credits of this app
    assert serper.usage.get(group_by="kind")
