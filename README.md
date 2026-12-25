[![Fjell SQL · Python. PostgreSQL and SQLite.](https://raw.githubusercontent.com/fjellgrunn/.github/852d51c72c2be6148576036a765d66b113c54f45/art/python-lib-sql.jpg)](https://getfjell.com/lib-sequelize.html?language=python)

[Field guide](https://getfjell.com/lib-sequelize.html?language=python) · [Diagram](https://getfjell.com/diagrams.html?language=python#flow-lib-sequelize) · [Connections](https://getfjell.com/architecture.html?language=python#part-lib-sequelize) · [Playbook](https://github.com/fjellgrunn/python-lib-sql/blob/f3514bd8d2bae6df3c2cd7302bc0349d8c1404b3/docs/playbooks.md) · [For agents](https://getfjell.com/agents.html)

# Fjell lib-sql for Python

> Keep a relational source of truth. Try the same local ID under two parents and check containment again after a transaction rolls back.

**Source preview · Python 3.11+ · Apache-2.0**

Guarded SQL persistence for Fjell Items in SQLite and PostgreSQL.

This adapter keeps one JSON Item per row, a binary-collated primary token and an index
on kind, parent token and identity. Primary records use an empty parent token. SQL can
therefore fetch a page of direct children without scanning each JSON body. Replacement
compares logical JSON first, then checks the exact stored representation in the write.
The connection owner controls commit and rollback. Call initialize only on an empty
dedicated schema. Existing normalized tables need a domain mapping and their own migrations.

## Try this checkout

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[dev]'
python -m pytest
```

SQLite needs no external driver. For PostgreSQL, install `python -m pip install -e '.[dev,postgres]'`
and pass a psycopg 3 connection to `SqlStore.postgres(connection)`.

```python
import sqlite3
from contextlib import closing
from pathlib import Path
from fjell_types import loads
from fjell_lib_sql import SqlStore

item = loads(Path("fixtures/items.json").read_text())[2]
with closing(sqlite3.connect(":memory:")) as db:
    store = SqlStore(db)
    store.initialize()
    store.create(item)
    assert store.get(item.key) == item
    db.rollback()
```

## Component boundary

- Python distribution `fjell-lib-sql` exposes `fjell_lib_sql`. See the [implementation](src/fjell_lib_sql/__init__.py) and [contract tests](tests).
- Related Fjell dependencies in this language — [types](https://github.com/fjellgrunn/python-types) · [core](https://github.com/fjellgrunn/python-core) · [validation](https://github.com/fjellgrunn/python-validation)
- The [component guide](https://getfjell.com/lib-sequelize.html) compares roles across languages. The [Python integration repository](https://github.com/fjellgrunn/python) assembles the components.
- Use the checkout with Git available. Source dependencies, when present, use reviewed Git revisions. This preview has no package-registry release.

[Agent instructions](AGENTS.md) · [Playbooks](docs/playbooks.md) · [Implementation status](https://getfjell.com/languages.html#row-lib-sequelize)
