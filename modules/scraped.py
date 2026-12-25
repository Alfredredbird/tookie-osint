"""Helpers for the data harvested from a profile (-H)."""


def scraped_fields(result):
    """Return only the fields that actually have a value."""
    data = result.get("data") or {}
    return {name: value for name, value in data.items() if value}
