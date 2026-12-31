"""The SDK against a fake service: no network. ``requests.request`` is replaced by ``fake``, which records what each
call SENDS and answers what the test says (shapes from the service's docs).

The table pins every SDK method to its route: a wrong path, method, body or header fails here, not at the caller.
"""
from datetime import datetime, timezone

import pytest

import serper_sdk.client as client_module
from serper_sdk import SerperService, SerperServiceError

URL = "https://api.example.test"
KEY = {"Authorization": "Bearer srp_test"}


class Answer:
    def __init__(self, status_code=200, body=None):
        self.status_code = status_code
        self._body = body
        self.content = b"" if body is None else b"x"
        self.text = str(body)

    def json(self):
        return self._body


@pytest.fixture
def fake(monkeypatch):
    class Fake(list):
        answer = Answer(200, {})

    calls = Fake()

    def request(method, url, params=None, json=None, headers=None, timeout=None):
        calls.append({"method": method, "url": url, "params": params, "body": json, "headers": headers})
        return calls.answer

    monkeypatch.setattr(client_module.requests, "request", request)
    return calls


@pytest.fixture
def serper():
    return SerperService(URL + "/", "srp_test")


ITEM = {"key": "term-1:places:p1-5", "input": {"q": "car rental Valletta", "gl": "mt"}, "metadata": {"term_id": "1"}}
SINCE = datetime(2026, 12, 1, tzinfo=timezone.utc)

ROUTES = [
    # (call, status answered, method, path, params, body, headers)
    (lambda s: s.account.me(), 200, "GET", "/me", None, None, KEY),
    (lambda s: s.apps.list(), 200, "GET", "/apps", None, None, KEY),
    (lambda s: s.apps.get("a1"), 200, "GET", "/apps/a1", None, None, KEY),
    (lambda s: s.keys.list(), 200, "GET", "/keys", None, None, KEY),
    (lambda s: s.batches.create("places", [ITEM], "client-42", "https://me.example/hooks", {"pages": 5}), 202,
     "POST", "/batches", None,
     {"user_id": "client-42", "callback_url": "https://me.example/hooks", "provider": "serper.dev", "kind": "places",
      "items": [ITEM], "options": {"pages": 5}}, KEY),
    (lambda s: s.batches.get("b1", works=True), 200, "GET", "/batches/b1", {"works": 1}, None, KEY),
    (lambda s: s.works.list(state="done,failed", metadata={"term_id": "1"}, limit=50), 200, "GET", "/works",
     {"state": "done,failed", "metadata": '{"term_id": "1"}', "limit": 50}, None, KEY),
    (lambda s: s.works.get("w1"), 200, "GET", "/works/w1", None, None, KEY),
    (lambda s: s.providers.list(), 200, "GET", "/providers", None, None, KEY),
    (lambda s: s.providers.credits(), 200, "GET", "/providers/serper.dev/credits", None, None, KEY),
    (lambda s: s.usage.get(group_by="app,kind", since=SINCE), 200, "GET", "/usage",
     {"group_by": "app,kind", "since": "2026-12-01T00:00:00+00:00"}, None, KEY),
]


@pytest.mark.parametrize("call,status,method,path,params,body,headers", ROUTES)
def test_each_method_calls_its_route(fake, serper, call, status, method, path, params, body, headers):
    fake.answer = Answer(status, {"batch_id": "b1"} if path == "/batches" else {"ok": True})
    call(serper)
    sent = fake[0]
    assert (sent["method"], sent["url"]) == (method, URL + path)
    assert sent["params"] == params
    assert sent["body"] == body
    assert sent["headers"] == headers


def test_every_key_already_sent_is_an_answer_not_an_error(fake, serper):
    refused = [{"key": "term-1:places:p1-5", "reason": "already_submitted", "state": "done"}]
    fake.answer = Answer(409, {"detail": {"message": "every item was refused", "refused": refused}})
    assert serper.batches.create("places", [ITEM], "u", "https://h") == {"refused": refused}


def test_by_key_prefers_the_work_still_alive(fake, serper):
    fake.answer = Answer(200, {"works": [{"work_id": "old", "state": "failed"}, {"work_id": "new", "state": "running"}]})
    assert serper.works.by_key("term-1:places:p1-5")["work_id"] == "new"
    assert fake[0]["params"] == {"key": "term-1:places:p1-5"}


def test_by_key_never_sent(fake, serper):
    fake.answer = Answer(200, {"works": [], "count": 0, "next_after": None})
    assert serper.works.by_key("term-9:places:p1-5") is None


def test_iterate_follows_the_pages(fake, serper, monkeypatch):
    pages = iter([Answer(200, {"works": [{"work_id": "w1"}, {"work_id": "w2"}], "next_after": "w2"}),
                  Answer(200, {"works": [{"work_id": "w3"}], "next_after": None})])
    calls = []

    def request(method, url, params=None, json=None, headers=None, timeout=None):
        calls.append(params)
        return next(pages)

    monkeypatch.setattr(client_module.requests, "request", request)
    assert [w["work_id"] for w in serper.works.iterate(state="done", limit=2)] == ["w1", "w2", "w3"]
    assert calls == [{"state": "done", "limit": 2}, {"state": "done", "limit": 2, "after": "w2"}]


def test_an_error_carries_the_status_and_the_services_words(fake, serper):
    fake.answer = Answer(403, {"detail": "this key lacks the scope 'batches:write'"})
    with pytest.raises(SerperServiceError) as raised:
        serper.batches.create("places", [ITEM], "u", "https://h")
    assert raised.value.status == 403
    assert raised.value.detail == "this key lacks the scope 'batches:write'"


def test_no_key_says_so_before_any_call(fake):
    with pytest.raises(SerperServiceError, match="no key"):
        SerperService(URL).works.list()
    assert list(fake) == []


def test_setting_an_account_up_is_not_in_the_sdk():
    """Users, apps, environments and keys are made by the operator or the console, never by an app (2026-12-13)."""
    serper = SerperService(URL, "srp_test")
    assert not hasattr(serper, "admin") and not hasattr(serper, "environments")
    assert not hasattr(serper.apps, "create") and not hasattr(serper.keys, "create")


def test_the_key_never_shows_in_repr():
    assert "srp_secret" not in repr(SerperService(URL, "srp_secret"))


def test_pulse_asks_the_service(fake, serper):
    fake.answer = Answer(200, {"turn": "production", "workers": []})
    assert serper.pulse() == {"turn": "production", "workers": []}
    assert (fake[0]["method"], fake[0]["url"], fake[0]["headers"]) == ("GET", URL + "/pulse", KEY)


def test_what_waits(fake, serper):
    fake.answer = Answer(200, {"works": [], "total": 0, "page": 1, "page_size": 25})
    assert serper.works.waiting(user_id="c-1", kind="places", search="malta")["total"] == 0
    assert (fake[0]["method"], fake[0]["url"]) == ("GET", URL + "/works/waiting")
    assert fake[0]["params"] == {"user_id": "c-1", "kind": "places", "search": "malta", "page": 1, "page_size": 25}
