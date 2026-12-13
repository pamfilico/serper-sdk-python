"""What can go wrong when asking the service. One class, with the HTTP status and the service's own words.

    status   means                                            example detail
    -------  -----------------------------------------------  ---------------------------------------------
    None     the service could not be reached, or no key       "no key for the Serper service"
    401      no key, or a wrong key                            "a valid key is required (Authorization: Bearer srp_…)"
    403      the key lacks the scope (or is an account key     "this key lacks the scope 'batches:write'"
             sending terms)
    404      not found, or not within the key's reach          "batch not found"
    400/422  the request itself is wrong                       {"message": …, "refused": [...]}
"""
from __future__ import annotations

from typing import Any


class SerperServiceError(Exception):
    def __init__(self, message: str, status: int | None = None, detail: Any = None):
        super().__init__(message)
        self.status = status
        self.detail = detail
