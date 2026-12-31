"""One class per group of the service's routes, in the same order as its docs. Each method is one route.

    account     GET /me
    apps        GET /apps · GET /apps/{id}
    keys        GET /keys
    batches     POST /batches · GET /batches/{id}
    works       GET /works (one page, or every page) · GET /works/{id} · by_key
    providers   GET /providers · GET /providers/{key}/credits
    usage       GET /usage

Only what an app does while it runs. Setting an account up (users, apps, environments, keys, pausing) is the
operator's and the console's work, done once, and is left out on purpose (owner, 2026-12-13): an app's key should
never need the scopes to make keys or apps.

Every method returns the service's JSON as it is (dicts and lists), except where the docstring says otherwise.
"""
from __future__ import annotations

import json
from datetime import datetime
from typing import TYPE_CHECKING, Iterator

from serper_sdk.types import Item, Receipt, Work

if TYPE_CHECKING:
    from serper_sdk.client import SerperService


def _when(value: datetime | str | None) -> str | None:
    """A time as the service reads it (ISO 8601)."""
    return value.isoformat() if isinstance(value, datetime) else value


def _without_empty(params: dict) -> dict:
    return {name: value for name, value in params.items() if value is not None}


class _Namespace:
    def __init__(self, service: "SerperService"):
        self._service = service

    def _call(self, method: str, path: str, params: dict | None = None, body=None, ok: tuple = (200,)):
        return self._service.request(method, path, params=params, body=body, ok=ok)


class Account(_Namespace):
    def me(self) -> dict:
        """The user and the key in use. Example: {"user": {"email": …}, "key": {"prefix": "srp_jvRI", "scopes": […]}}."""
        return self._call("GET", "/me")


class Apps(_Namespace):
    def list(self) -> list:
        """The apps within the key's reach, with their environments."""
        return self._call("GET", "/apps")

    def get(self, app_id: str) -> dict:
        return self._call("GET", f"/apps/{app_id}")


class Keys(_Namespace):
    def list(self) -> list:
        """The keys within reach, by prefix only: a key is shown once, when it is made."""
        return self._call("GET", "/keys")


class Batches(_Namespace):
    def create(self, kind: str, items: list[Item], user_id: str, callback_url: str,
               options: dict | None = None) -> Receipt:
        """Send search terms for ``kind`` ("places" | "search"). Each item: {"key", "input": {"q", "gl", "hl",
        "location", "pages", "page_from"}, "metadata"}. Returns the receipt, at once; refused keys are in
        receipt["refused"] with their reason.

        Every key already submitted (409) is not an error: the answer is {"refused": [...]}. Ask ``works.by_key``
        for those. Example refusal: {"key": "term-8f2c:places:p1-5", "reason": "already_submitted", "state": "done"}.
        """
        body = {"user_id": user_id, "callback_url": callback_url, "provider": "serper.dev", "kind": kind,
                "items": items}
        if options:
            body["options"] = options
        answer = self._call("POST", "/batches", body=body, ok=(202, 409))
        if isinstance(answer, dict) and "batch_id" not in answer:
            return {"refused": (answer.get("detail") or {}).get("refused", [])}
        return answer

    def get(self, batch_id: str, works: bool = False) -> dict:
        """The batch now: state, counts, usage; with works=True also every work (key, metadata, state, result)."""
        return self._call("GET", f"/batches/{batch_id}", params={"works": 1} if works else None)


class Works(_Namespace):
    def page(self, state: str | None = None, batch_id: str | None = None, user_id: str | None = None,
             provider: str | None = None, kind: str | None = None, key: str | None = None,
             metadata: dict | None = None, after: str | None = None, limit: int | None = None) -> dict:
        """One page: {"works": [...], "count": n, "next_after": id | None}. ``state``: "done,failed";
        ``metadata``: matched by containment, e.g. {"term_id": "8f2c"}."""
        params = {"state": state, "batch_id": batch_id, "user_id": user_id, "provider": provider, "kind": kind,
                  "key": key, "metadata": json.dumps(metadata) if metadata is not None else None, "after": after,
                  "limit": limit}
        return self._call("GET", "/works", params=_without_empty(params))

    def list(self, **filters) -> list[Work]:
        """The works of one page (filters as ``page``)."""
        return self.page(**filters).get("works") or []

    def iterate(self, **filters) -> Iterator[Work]:
        """Every work matching, page after page. Example: for work in serper.works.iterate(state="failed"): …"""
        after = filters.pop("after", None)
        while True:
            page = self.page(after=after, **filters)
            yield from page.get("works") or []
            after = page.get("next_after")
            if not after:
                return

    def waiting(self, user_id: str | None = None, kind: str | None = None, state: str | None = None,
                search: str | list[str] | None = None, page: int = 1, page_size: int = 25) -> dict:
        """What is not searched yet, the longest waiting first: {"works": [...], "total": 41, "page": 1, "page_size":
        25}. ``user_id``: your own user on the batch; ``search``: any of these in the input or the metadata."""
        params = {"user_id": user_id, "kind": kind, "state": state, "search": search or None, "page": page,
                  "page_size": page_size}
        return self._call("GET", "/works/waiting", params=_without_empty(params))

    def get(self, work_id: str) -> Work:
        """One work in full: key, metadata, input, result, attempts, and its parts (each page serper.dev answered)."""
        return self._call("GET", f"/works/{work_id}")

    def by_key(self, key: str) -> Work | None:
        """The work for this key as it is now, or None (never sent). A key that failed and was sent again has two
        works: the one still alive wins, else the last. Example: {"state": "running", "retries": 1, …}."""
        found = self.list(key=key)
        if not found:
            return None
        alive = [work for work in found if work.get("state") != "failed"]
        return (alive or found)[-1]


class Providers(_Namespace):
    def list(self) -> list:
        """Every provider, its kinds, and whether it is paused."""
        return self._call("GET", "/providers")

    def credits(self, provider: str = "serper.dev") -> dict:
        """The provider's balance, asked now (free)."""
        return self._call("GET", f"/providers/{provider}/credits")


class Usage(_Namespace):
    def get(self, group_by: str | None = None, app_id: str | None = None, environment_id: str | None = None,
            since: datetime | str | None = None, until: datetime | str | None = None) -> dict:
        """Units spent within the key's reach, grouped. ``group_by``: e.g. "app,kind" or "kind"."""
        params = {"group_by": group_by, "app_id": app_id, "environment_id": environment_id, "since": _when(since),
                  "until": _when(until)}
        return self._call("GET", "/usage", params=_without_empty(params))
