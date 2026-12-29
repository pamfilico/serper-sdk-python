# serper-sdk-python

Python SDK for the Serper service: post search terms, get Google Places and web search results back by webhook.
Each term is searched once, every page is kept, credits are counted. The service holds the serper.dev key and spends
the credits; your app holds only its own key (`srp_…`). The SDK has no address of its own: you give it the address
of the install you use.

- [Overview](#overview)
- [Install](#install)
- [Keys](#keys)
- [Quickstart](#quickstart)
- [Every method](#every-method)
- [Send terms](#send-terms)
- [Item keys: searched once](#item-keys-searched-once)
- [What a term returns](#what-a-term-returns)
- [Going deeper later](#going-deeper-later)
- [The webhook](#the-webhook)
- [Find works](#find-works)
- [Credits and usage](#credits-and-usage)
- [Types](#types)
- [Errors](#errors)
- [Versions](#versions)

## Overview

```mermaid
sequenceDiagram
  participant A as Your app
  participant S as Serper service
  participant G as serper.dev
  A->>S: batches.create(kind, items)
  S-->>A: receipt at once (accepted, refused per key)
  S->>G: each term, page by page
  G-->>S: places / results
  S->>A: webhook to callback_url (item.done … batch.ended)
  A->>S: works.by_key(key): read the result before saving it
```

Your app hands search terms over and gets an answer at once. The searching happens after the answer; each term comes
back on its own, as it finishes.

## Install

```bash
poetry add "git+https://github.com/pamfilico/serper-sdk-python.git#v0.2.0"
```

Python 3.11+, one dependency (`requests`).

## Keys

The operator of the service gives you an account; in it you make an app, and the app's environment key (`srp_…`,
scopes `batches:read`, `batches:write`, `usage:read`) is the one your app uses. The account key cannot send terms
(403). Setting an account up (users, apps, environments, keys) is done once, by the operator or in the console: it is
not in the SDK, so an app's key never needs those scopes. Keep the key in your settings, never in code.

```python
from serper_sdk import SerperService

serper = SerperService(api_url="https://<your Serper service>", api_key=settings.serper_key)
```

## Quickstart

```python
receipt = serper.batches.create(
    "places",
    [{"key": "term-91ab:places:p1-5",
      "input": {"q": "car rental Valletta", "gl": "mt", "pages": 5},
      "metadata": {"term_id": "91ab"}}],
    user_id="client-42",
    callback_url="https://you.example/webhooks/serper",
)
receipt["refused"]          # [] : every term was accepted

work = serper.works.by_key("term-91ab:places:p1-5")
work["state"]               # "queued" → "running" → "done"
work["result"]["results"][0]["title"]       # "Smarter Car Rentals"
```

## Every method

Grouped as the service's routes are; each returns the service's JSON as plain dicts and lists.

| Method | Route | Gives |
|---|---|---|
| `health()` | `GET /health` | `{"status": "ok", "service": "serper"}`; needs no key |
| `pulse()` | `GET /pulse` | is the work moving: workers, what waits, what finished |
| `account.me()` | `GET /me` | the user and the key in use |
| `apps.list()` · `apps.get(id)` | `GET /apps` · `/apps/{id}` | the apps within reach, with their environments |
| `keys.list()` | `GET /keys` | the keys within reach, by prefix |
| `batches.create(kind, items, user_id, callback_url, options=None)` | `POST /batches` | the receipt |
| `batches.get(id, works=False)` | `GET /batches/{id}` | the batch now; `works=True` adds every work |
| `works.page(**filters)` | `GET /works` | one page: `{"works", "count", "next_after"}` |
| `works.list(**filters)` | `GET /works` | the works of one page |
| `works.iterate(**filters)` | `GET /works`, page after page | every work matching |
| `works.get(id)` | `GET /works/{id}` | one work in full, with each page serper.dev answered |
| `works.by_key(key)` | `GET /works?key=` | the work for a key now, or `None` |
| `providers.list()` | `GET /providers` | the providers, their kinds, paused or not |
| `providers.credits(provider="serper.dev")` | `GET /providers/{key}/credits` | the balance, asked now |
| `usage.get(group_by, app_id, environment_id, since, until)` | `GET /usage` | units spent, grouped |

## Send terms

`batches.create(kind, items, user_id, callback_url, options=None)`

| Argument | Rule |
|---|---|
| `kind` | `places` (Google Places) or `search` (web search) |
| `items[].key` | your id for the term, up to 300 characters. Searched once: see below |
| `items[].input.q` | the query, e.g. `car rental Mellieha` |
| `items[].input.gl`, `hl`, `location` | country (2 letters), language, place: passed to serper.dev as they are |
| `items[].input.pages` | how deep: 1 to 50 pages (default 5) |
| `items[].input.page_from` | the first page to ask (default 1): going deeper later |
| `items[].metadata` | your own object: your ids. Never read by the service; returned with the result |
| `user_id` | your user or tenant the work is for: on every webhook, and a key for usage |
| `callback_url` | where the webhooks go |

The answer is the receipt, returned before anything is searched. Keys it did not take are in `receipt["refused"]`
with their reason; the rest goes ahead.

| Reason | When |
|---|---|
| `no_key` / `key_too_long` | no key, or more than 300 characters |
| `twice_in_batch` | the same key twice in one call: the second is refused |
| `q_is_required` | no query |
| `already_submitted` | the key was sent before and is waiting, running or done; comes with its `work_id` and `state` |

When every key was already submitted the service answers 409; the SDK returns that as `{"refused": [...]}`, not an
error: ask `works.by_key` for those results.

## Item keys: searched once

Every search costs credits, and an app that retries after a timeout cannot tell whether the first call got in. So the
service refuses a key it already has:

| The key was sent before and its work is… | A new item with that key is… |
|---|---|
| queued, running, retrying or done | refused: `already_submitted` |
| failed | accepted (send it again to try again) |
| never seen | accepted |

Put the depth in the key (`term-91ab:places:p1-5`), so asking for more pages later is a new key.

## What a term returns

`works.by_key(key)["result"]`, for a term done:

```json
{
  "page_from": 1, "pages_requested": 5, "pages_fetched": 3, "stopped": "empty_page",
  "results": [
    {"page": 1, "position": 1, "title": "Drifter Cabs & Car Hire Malta", "cid": "7703824174296288911",
     "website": "http://www.drifter.com.mt/", "phone": "2152 3535",
     "address": "87, Triq Gorg Borg Olivier Il-Mellieħa, MLH 1221", "category": "Car rental agency",
     "rating": 4.7, "rating_count": 2100, "latitude": 35.95803, "longitude": 14.361919}
  ]
}
```

| `stopped` | Means |
|---|---|
| `empty_page` | Google ran out: the last page was empty (still paid for, and counted) |
| `range_complete` | every page asked had results: there may be more. Go deeper from the next page |

Web search (`kind="search"`) returns `title`, `link`, `snippet`, `position` and `page` per row.

## Going deeper later

A term searched to page 5 that stopped with `range_complete` continues from page 6 with a new key:

```python
serper.batches.create("places", [{"key": "term-8f2c:places:p6-10",
                                  "input": {"q": "car rental St Paul's Bay", "gl": "mt", "page_from": 6, "pages": 5},
                                  "metadata": {"term_id": "8f2c"}}],
                      user_id="client-42", callback_url="https://you.example/webhooks/serper")
```

Only pages 6 to 10 are asked and paid for.

## The webhook

The service posts to your `callback_url` about every 10 seconds while terms finish, one post carrying every event
since the last:

```json
{"batch_id": "8132…", "event_id": "67c2…", "user_id": "client-42", "kind": "places",
 "events": [
   {"kind": "item.done", "work_id": "bcde…", "key": "term-91ab:places:p1-5", "metadata": {"term_id": "91ab"},
    "state": "done", "units": 2, "result": {"pages_fetched": 2, "stopped": "empty_page", "results": ["…"]}},
   {"kind": "batch.ended", "counts": {"done": 10, "failed": 0}}
 ]}
```

**The webhook is not signed.** Treat it as a nudge: take the keys from it, keep the ones you sent, and read each with
`works.by_key` before saving anything.

```python
def receive(body):
    for event in body.get("events", []):
        if event.get("kind") in ("item.done", "item.failed") and is_mine(event.get("key")):
            work = serper.works.by_key(event["key"])        # the truth, asked with your key
            if work and work["state"] == "done":
                save(work["metadata"]["term_id"], work["result"]["results"])
            elif work and work["state"] == "failed":
                mark_failed(work["metadata"]["term_id"], work.get("reason"))
    return 200          # answer within 10 seconds; save in a background job if it takes longer
```

Answer 2xx within 10 seconds; anything else is tried again for 24 hours. The same event can arrive twice: the key
makes saving it twice harmless. No webhook at all (your app cannot be reached)? Ask `works.by_key` for the keys you
sent a while ago: same answer.

## Find works

`works.page(**filters)` gives one page; `works.list` its works; `works.iterate` every page in turn.

| Filter | Example |
|---|---|
| `state` | `"done,failed"` |
| `kind` | `"places"` |
| `key` | `"term-91ab:places:p1-5"` |
| `batch_id`, `user_id` | `"client-42"` |
| `metadata` | `{"term_id": "91ab"}` (matched by containment) |
| `limit`, `after` | paging: `works.page` returns `next_after`; `works.iterate` follows it for you |

```python
for work in serper.works.iterate(state="failed", kind="places"):
    print(work["key"], work.get("reason"))
```

## Credits and usage

`providers.credits()`: serper.dev's balance, asked now (free). `usage.get(group_by="kind", since=…)`: the units your
key's apps spent, grouped (`app`, `environment`, `kind`, …).

## Types

The shapes are TypedDicts, for your editor and type checker: `Item`, `TermInput`, `Receipt`, `Refusal`, `Work`,
`TermResult`, `PlaceRow`, `SearchRow`. At run time everything is a plain dict, so a field the service adds later
never breaks an older SDK.

```python
from serper_sdk import Item

item: Item = {"key": "term-91ab:places:p1-5", "input": {"q": "car rental Valletta", "gl": "mt"}}
```

## Is the work moving?

`pulse()` answers with totals of the whole service: the workers seen in the last 90 seconds, what waits and since when,
what finished in the last hour, webhooks that could not be delivered, and paused providers. `health` only says the API
is up. Send a free `echo` item with `user_id` `"pulse"` now and then: it is counted apart, under `test`, and deleted
after a day.

## Errors

Every failure is a `SerperServiceError` with `status` (the HTTP status, or `None` when the service could not be
reached) and `detail` (the service's words):

| Raised when | Example |
|---|---|
| no key given | `no key for the Serper service` (before any call) |
| a wrong key | `GET /works: HTTP 401: …` |
| the account key used to send terms | `POST /batches: HTTP 403: …` |
| every item refused for a reason other than `already_submitted` | `POST /batches: HTTP 400: …` |
| the service is down | `GET /works: the service could not be reached: …` |

## Versions

Releases are tags (`vX.Y.Z`); see [CHANGELOG.md](CHANGELOG.md). Pin one in your install line.

## Develop

```bash
make test        # no network: requests is replaced by a fake service
```

`tests/test_against_a_service.py` runs every method against a real install whose serper.dev is a fake (skipped
unless `SERPER_SDK_TEST_URL` and `SERPER_SDK_TEST_ADMIN_TOKEN` are set; its docstring says how).
