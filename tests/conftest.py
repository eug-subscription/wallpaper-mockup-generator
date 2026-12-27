"""Marks every test that uses a database `database`: the build gate runs those on Postgres too (tests/database.py)."""

import pytest

DATABASE_FIXTURES = {"env", "alembic"}


def pytest_configure(config):
    config.addinivalue_line("markers", "database: uses a database, so it runs on Postgres too")


def pytest_collection_modifyitems(items):
    for item in items:
        if DATABASE_FIXTURES & set(item.fixturenames):
            item.add_marker(pytest.mark.database)
