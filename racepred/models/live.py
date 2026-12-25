"""Weights learned from the app's own teams, used in place of the ones that ship with the code.

The server puts them here (server/coach_api/live_models.py) and the models read them. With nothing set,
as in the validation scripts and the Streamlit app, every model uses its shipped weights.
"""

from __future__ import annotations

_state: tuple[dict, str | None] = ({}, None)


def use(weights: dict | None, label: str | None = None) -> None:
    """weights: model name -> its whole weights dict. None goes back to the shipped ones."""
    global _state
    _state = (weights or {}, label if weights else None)  # one assignment, so readers never see half of it


def get(name: str) -> dict | None:
    return _state[0].get(name)


def label() -> str | None:
    """When the weights in use were learned, or None for the shipped ones."""
    return _state[1]
