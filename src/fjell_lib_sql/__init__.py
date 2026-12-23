"""SQL document table shared with the Rust preview."""

from __future__ import annotations

import sqlite3
from typing import Any

from fjell_core import Conflict, Duplicate
from fjell_types import Invalid, Item, Key
from fjell_validation import same_identity, validate_page


def _owner(key: Key | None) -> str:
    return key.token() if key else ""


# Identical schema for both language previews. Tokens are compared as bytes, not natural-language text.
class SqlStore:
    """A document table with an indexed parent. The caller owns the connection and transaction."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self._db: Any = connection
        self._pg = False

    @classmethod
    def postgres(cls, connection: Any) -> SqlStore:
        """Use a psycopg 3 synchronous connection. No driver needed for SQLite."""
        store = cls.__new__(cls)
        store._db = connection
        store._pg = True
        return store

    def _exec(self, sql: str, args: tuple[Any, ...] = ()) -> Any:
        return self._db.execute(sql.replace("?", "%s") if self._pg else sql, args)

    def initialize(self) -> None:
        """Explicit opt-in DDL. Run against a new schema, never a production migration."""
        collation = 'COLLATE "C"' if self._pg else "COLLATE BINARY"
        self._exec(f"""CREATE TABLE IF NOT EXISTS fjell_items (
            token TEXT {collation} PRIMARY KEY NOT NULL,
            kt TEXT {collation} NOT NULL, owner TEXT {collation} NOT NULL,
            body TEXT {collation} NOT NULL)""")
        self._exec("CREATE INDEX IF NOT EXISTS fjell_parent ON fjell_items (kt, owner, token)")

    @staticmethod
    def _item(row: tuple[str, str, str, str]) -> Item:
        token, kt, owner, body = row
        item = Item.from_json(body)
        if token != item.key.token() or kt != item.key.kt or owner != _owner(item.key.parent()):
            raise Invalid("inconsistent stored identity")
        return item

    def get(self, key: Key) -> Item | None:
        row = self._exec(
            "SELECT token, kt, owner, body FROM fjell_items WHERE token = ?", (key.token(),)
        ).fetchone()
        return self._item(row) if row else None

    def children(
        self, kt: str, parent: Key | None, *, limit: int = 50, offset: int = 0
    ) -> list[Item]:
        validate_page(kt, limit, offset)
        rows = self._exec(
            """SELECT token, kt, owner, body FROM fjell_items
            WHERE kt = ? AND owner = ? ORDER BY token LIMIT ? OFFSET ?""",
            (kt, _owner(parent), limit, offset),
        )
        return [self._item(row) for row in rows]

    def create(self, item: Item) -> None:
        key = item.key
        inserted = self._exec(
            """INSERT INTO fjell_items (token, kt, owner, body)
          VALUES (?, ?, ?, ?) ON CONFLICT (token) DO NOTHING""",
            (key.token(), key.kt, _owner(key.parent()), item.to_json()),
        )
        if inserted.rowcount != 1:
            raise Duplicate

    def _match(self, expected: Item) -> tuple[str, str, str, str]:
        # Writers can serialize the same JSON with different whitespace or
        # exponent notation. Compare parsed content, then guard the mutation
        # with the exact bytes just read to close the read/write race.
        key = expected.key
        row = self._exec(
            "SELECT token, kt, owner, body FROM fjell_items WHERE token = ?", (key.token(),)
        ).fetchone()
        if not row or self._item(row) != expected:
            raise Conflict
        return (key.token(), key.kt, _owner(key.parent()), row[3])

    def replace(self, expected: Item, replacement: Item) -> None:
        same_identity(expected, replacement)
        updated = self._exec(
            """UPDATE fjell_items SET body = ?
          WHERE token = ? AND kt = ? AND owner = ? AND body = ?""",
            (replacement.to_json(), *self._match(expected)),
        )
        if updated.rowcount != 1:
            raise Conflict

    def remove(self, expected: Item) -> None:
        removed = self._exec(
            """DELETE FROM fjell_items
          WHERE token = ? AND kt = ? AND owner = ? AND body = ?""",
            self._match(expected),
        )
        if removed.rowcount != 1:
            raise Conflict
