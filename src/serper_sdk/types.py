"""The shapes the service takes and gives, as TypedDicts: editor hints and type checks, no runtime cost.

Answers stay plain dicts. A field the service adds later just shows up; nothing breaks on an old SDK. Why not pydantic
(2026-12-13): the service already checks every item and says why it refused one, a second copy of those rules here
would drift, and a pydantic pin would decide which apps can install the SDK.
"""
from __future__ import annotations

from typing import Any, NotRequired, TypedDict


class TermInput(TypedDict):
    q: str                              # "car rental Valletta"
    gl: NotRequired[str]                # country, 2 letters: "mt"
    hl: NotRequired[str]                # language: "en"
    location: NotRequired[str]          # "Malta"
    pages: NotRequired[int]             # 1..50, default 5
    page_from: NotRequired[int]         # default 1; 6 = going deeper from page 6


class Item(TypedDict):
    key: str                            # yours, up to 300 characters: "term-91ab:places:p1-5"
    input: TermInput
    metadata: NotRequired[dict[str, Any]]   # yours, returned as sent: {"term_id": "91ab"}


class Refusal(TypedDict):
    key: str
    reason: str                         # "already_submitted", "q_is_required", "key_too_long", "twice_in_batch", …
    work_id: NotRequired[str]           # already_submitted only
    state: NotRequired[str]


class Receipt(TypedDict):
    batch_id: NotRequired[str]          # absent when every key was refused (409)
    works_total: NotRequired[int]
    refused: list[Refusal]


class PlaceRow(TypedDict, total=False):
    page: int
    position: int
    title: str                          # "Drifter Cabs & Car Hire Malta"
    cid: str
    website: str
    address: str
    phone: str
    category: str
    rating: float
    rating_count: int
    latitude: float
    longitude: float


class SearchRow(TypedDict, total=False):
    page: int
    position: int
    title: str
    link: str
    snippet: str


class TermResult(TypedDict, total=False):
    page_from: int
    pages_requested: int
    pages_fetched: int
    stopped: str                        # "empty_page" | "range_complete"
    results: list[Any]                  # PlaceRow for places, SearchRow for search


class Work(TypedDict, total=False):
    work_id: str
    batch_id: str
    key: str
    kind: str
    state: str                          # "queued" | "running" | "retrying" | "done" | "failed"
    metadata: dict[str, Any]
    result: TermResult
    reason: str                         # why it failed
    units: int                          # credits spent
