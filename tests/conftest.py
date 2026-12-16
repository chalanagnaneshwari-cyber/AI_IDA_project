"""Shared test fixtures.

Every test uses a throw-away SQLite file so the project database is never
modified by the test suite.
"""

from __future__ import annotations

import pytest

from modules import database


@pytest.fixture(autouse=True)
def isolated_database(tmp_path, monkeypatch):
    """Redirect all database writes to a temporary file for every test."""
    db_path = str(tmp_path / "test_diagnostics.db")
    monkeypatch.setattr(database, "DB_PATH", db_path)
    database.init_db()
    return db_path
