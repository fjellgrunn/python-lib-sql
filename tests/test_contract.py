import os
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from threading import Barrier

import pytest
from fjell_core import Conflict, Duplicate, copy_verified
from fjell_types import Invalid, Key, loads

from fjell_lib_sql import SqlStore

ITEMS = loads((Path(__file__).parent.parent / "fixtures/items.json").read_text())
ENTRY = ITEMS[2]


class Source:
    def __init__(self, items):
        self.rows = {i.key: i for i in items}

    def get(self, key):
        return self.rows.get(key)


def exercise(store, original):
    edited = original.with_fields(category="reference")
    store.create(original)
    with pytest.raises(Duplicate):
        store.create(edited)
    assert store.get(original.key) == original
    with pytest.raises(Invalid):
        store.replace(original, ITEMS[0])
    store.replace(original, edited)
    with pytest.raises(Conflict):
        store.remove(original)
    with pytest.raises(Conflict):
        store.replace(original, original)
    assert store.get(original.key) == edited
    store.remove(edited)
    assert store.get(original.key) is None


def test_crud_and_rollback():
    with closing(sqlite3.connect(":memory:")) as db:
        store = SqlStore(db)
        store.initialize()
        exercise(store, ENTRY)
        store.create(ENTRY)
        db.rollback()
        assert store.get(ENTRY.key) is None


def test_paging_and_stored_identity():
    with closing(sqlite3.connect(":memory:")) as db:
        store = SqlStore(db)
        store.initialize()
        for item in reversed(ITEMS):
            store.create(item)
        assert store.children("entry", None) == []
        assert store.children("account", None) == ITEMS[:1]
        assert store.children("entry", ITEMS[1].key, limit=1, offset=1) == ITEMS[3:4]
        foreign = Key("account", "acct-8").child("statement", "2026-11")
        assert store.children("entry", foreign) == []
        with pytest.raises(Invalid):
            store.children("entry", None, limit=0)
        db.execute("UPDATE fjell_items SET owner='' WHERE kt='entry'")
        with pytest.raises(Invalid):
            store.get(ENTRY.key)
        with pytest.raises(Invalid):
            store.remove(ENTRY)


def test_two_connections_one_winner(tmp_path):
    path = tmp_path / "test.db"
    with closing(sqlite3.connect(path)) as db:
        SqlStore(db).initialize()
    barrier = Barrier(2, timeout=15)

    def compete(n):
        with closing(sqlite3.connect(path, isolation_level=None, timeout=10)) as db:
            store = SqlStore(db)
            item = ENTRY.with_fields(revision=n)
            barrier.wait()
            try:
                store.create(item)
            except Duplicate:
                return None
            return item

    with ThreadPoolExecutor(2) as pool:
        winners = [i for i in pool.map(compete, [1, 2]) if i is not None]
    with closing(sqlite3.connect(path, isolation_level=None)) as db:
        original = SqlStore(db).get(ENTRY.key)
        assert winners == [original]

    def change(n):
        with closing(sqlite3.connect(path, isolation_level=None, timeout=10)) as db:
            store = SqlStore(db)
            item = original.with_fields(revision=n)
            barrier.wait()
            try:
                store.replace(original, item)
            except Conflict:
                return None
            return item

    with ThreadPoolExecutor(2) as pool:
        winners = [i for i in pool.map(change, [3, 4]) if i is not None]
    with closing(sqlite3.connect(path)) as db:
        assert winners == [SqlStore(db).get(ENTRY.key)]


@pytest.mark.skipif(
    not os.getenv("FJELL_TEST_DSN"), reason="needs an isolated PostgreSQL connection"
)
def test_postgres():
    import psycopg

    with closing(psycopg.connect(os.environ["FJELL_TEST_DSN"])) as db:
        db.execute("CREATE TEMP TABLE fjell_session_marker (id int)")
        db.execute("SET LOCAL search_path = pg_temp")
        store = SqlStore.postgres(db)
        store.initialize()
        exercise(store, ENTRY)
        store.create(ENTRY)
        assert store.children("entry", ENTRY.key.parent()) == [ENTRY]
        db.rollback()


def test_sql_uses_original_representation_for_guard():
    import json

    with closing(sqlite3.connect(":memory:")) as db:
        store = SqlStore(db)
        store.initialize()
        store.create(ENTRY)
        db.execute("UPDATE fjell_items SET body=?", (json.dumps(ENTRY.to_dict(), indent=4),))
        edit = ENTRY.with_fields(amountMinor=107)
        store.replace(ENTRY, edit)
        assert store.get(edit.key) == edit


@pytest.mark.parametrize("spelling", ["-1250.0", "-1.25e3", "-125000e-2"])
def test_sql_numeric_reencoding_preserves_guards(spelling):
    with closing(sqlite3.connect(":memory:")) as db:
        store = SqlStore(db)
        store.initialize()
        store.create(ENTRY)
        body = ENTRY.to_json().replace("-1250", spelling)
        db.execute("UPDATE fjell_items SET body=?", (body,))
        assert store.get(ENTRY.key) == ENTRY
        assert not copy_verified(Source([ENTRY]), store, ENTRY.key)
        for value in (-1250.5, -1249, "-1250", True):
            different = ENTRY.with_fields(amountMinor=value)
            with pytest.raises(Conflict):
                store.replace(different, ENTRY)
            with pytest.raises(Conflict):
                store.remove(different)
        assert db.execute("SELECT body FROM fjell_items").fetchone()[0] == body
        edited = ENTRY.with_fields(category="stationery")
        store.replace(ENTRY, edited)
        assert store.get(ENTRY.key) == edited
        db.execute("UPDATE fjell_items SET body=?", (body,))
        store.remove(ENTRY)
        assert store.get(ENTRY.key) is None


@pytest.mark.parametrize("operation", ["replace", "remove"])
def test_commit_between_read_and_write_cannot_lose_change(tmp_path, operation):
    """A second connection commits after the logical comparison, before the statement."""
    db = tmp_path / "between.db"
    winner = ENTRY.with_fields(category="committed elsewhere")
    with (
        closing(sqlite3.connect(db, isolation_level=None)) as first,
        closing(sqlite3.connect(db, isolation_level=None)) as second,
    ):
        other = SqlStore(second)

        class Interleaved(SqlStore):
            def _match(self, expected):
                predicate = super()._match(expected)
                other.replace(expected, winner)
                return predicate

        writer = Interleaved(first)
        writer.initialize()
        writer.create(ENTRY)
        with pytest.raises(Conflict):
            if operation == "replace":
                writer.replace(ENTRY, ENTRY.with_fields(category="stale"))
            else:
                writer.remove(ENTRY)
        assert other.get(ENTRY.key) == writer.get(ENTRY.key) == winner
