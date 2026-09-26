"""State cleanup used by the optional challenge teardown endpoint."""

from __future__ import annotations

from vera.state import SQLiteState


def clear_test_state(state: SQLiteState) -> None:
    state.clear_all()

