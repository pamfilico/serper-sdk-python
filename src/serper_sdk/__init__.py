"""Python SDK for the Serper service: send search terms, ask what happened to each. See client.py."""
from serper_sdk.client import SerperService
from serper_sdk.errors import SerperServiceError
from serper_sdk.types import (Item, PlaceRow, Receipt, Refusal, SearchRow, TermInput, TermResult, Work)

__all__ = ["SerperService", "SerperServiceError", "Item", "TermInput", "Receipt", "Refusal", "Work", "TermResult",
           "PlaceRow", "SearchRow"]
__version__ = "0.2.0"
