"""The SDK's entry point: one client for one install of the Serper service, its routes grouped as the service's are.

    serper = SerperService(api_url="https://<your Serper service>", api_key="srp_…")

    serper.health()                                     the only route that needs no key
    serper.pulse()                                      is the work moving: workers, what waits, what finished
    serper.account.me()
    serper.apps.list() · get(id)
    serper.keys.list()
    serper.batches.create(kind, items, user_id, callback_url, options) · get(id, works=True)
    serper.works.page(**filters) · list(**filters) · iterate(**filters) · get(id) · by_key(key)
    serper.providers.list() · credits("serper.dev")
    serper.usage.get(group_by, app_id, environment_id, since, until)

Why an SDK with its own address and key (2026-12-13): the service can be installed anywhere, so the SDK knows no
address of its own. A caller builds one client from its own settings and passes nothing else.

Plain HTTP over ``requests``: every call is ``request()``, so one place sends the key, the timeout and reads errors.
Does NOT save anything or retry, and does NOT set accounts up (users, apps, keys: the operator's work).
"""
from __future__ import annotations

from typing import Any

import requests

from serper_sdk.errors import SerperServiceError
from serper_sdk.namespaces import Account, Apps, Batches, Keys, Providers, Usage, Works

#: Seconds per call: the service answers at once (the searching happens after the answer)
TIMEOUT = 20


class SerperService:
    def __init__(self, api_url: str, api_key: str | None = None, timeout: float = TIMEOUT):
        self.api_url = api_url.rstrip("/")
        self.api_key = api_key
        self.timeout = timeout
        self.account = Account(self)
        self.apps = Apps(self)
        self.keys = Keys(self)
        self.batches = Batches(self)
        self.works = Works(self)
        self.providers = Providers(self)
        self.usage = Usage(self)

    def __repr__(self) -> str:
        return f"SerperService({self.api_url!r})"          # never the key

    def _headers(self) -> dict:
        if not self.api_key:
            raise SerperServiceError("no key for the Serper service (SerperService(api_key=…))")
        return {"Authorization": f"Bearer {self.api_key}"}

    def request(self, method: str, path: str, params: dict | None = None, body: Any = None,
                ok: tuple = (200,)) -> Any:
        """One call. Returns the JSON answer (None for an empty one) when the status is in ``ok``; else raises
        SerperServiceError with the status and the service's ``detail``."""
        try:
            response = requests.request(method, f"{self.api_url}{path}", params=params, json=body,
                                        headers=self._headers(), timeout=self.timeout)
        except requests.RequestException as error:
            raise SerperServiceError(f"{method} {path}: the service could not be reached: {error}") from error
        answer = None
        if response.content:
            try:
                answer = response.json()
            except ValueError:
                answer = response.text
        if response.status_code in ok:
            return answer
        detail = answer.get("detail", answer) if isinstance(answer, dict) else answer
        raise SerperServiceError(f"{method} {path}: HTTP {response.status_code}: {str(detail)[:300]}",
                                 status=response.status_code, detail=detail)

    def health(self) -> dict:
        """{"status": "ok", "service": "serper"} when the service is up. Needs no key."""
        try:
            response = requests.get(f"{self.api_url}/health", timeout=self.timeout)
        except requests.RequestException as error:
            raise SerperServiceError(f"GET /health: the service could not be reached: {error}") from error
        if response.status_code != 200:
            raise SerperServiceError(f"GET /health: HTTP {response.status_code}", status=response.status_code)
        return response.json()

    def pulse(self) -> dict:
        """Is the work moving? Totals of the whole service: ``turn`` (whose workers take the work), ``workers`` seen in
        the last 90 s, ``works`` (waiting, oldest_waiting_at, running, done_last_hour, failed_last_hour,
        last_finished_at, …), ``webhooks`` not delivered, ``paused_providers``, and ``test`` (works sent with
        user_id "pulse", counted apart and deleted after a day)."""
        return self.request("GET", "/pulse")
