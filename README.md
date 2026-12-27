# fjell-lib-sql · Python

Store complete JSON Items and indexed keys in SQLite or PostgreSQL using a supplied Python connection. The application controls transaction boundaries.

[Source preview 0.1.0a1](https://github.com/fjellgrunn/python-lib-sql/tree/f3514bd8d2bae6df3c2cd7302bc0349d8c1404b3) · [Tests](tests) · [Integration checks](docs/playbooks.md)

## Query direct children

Query entries by kind and by the complete token of the parent statement. To test the query, create statement `3` under accounts `A` and `B`. A request for the first statement’s entries must exclude every row from the second account.

**Public API** · `SqlStore`

## Install in an application

Use Python 3.11 or later with Git. Run this in a virtual environment. Omit `[postgres]` if you only need SQLite.

```sh
python -m pip install 'fjell-lib-sql[postgres] @ git+https://github.com/fjellgrunn/python-lib-sql@f3514bd8d2bae6df3c2cd7302bc0349d8c1404b3'
```

[Run the SQLite example in three languages](https://getfjell.com/getting-started.html#sqlite).

[API reference](https://getfjell.com/lib-sequelize.html?language=python) · [Diagram](https://getfjell.com/diagrams.html?language=python#flow-lib-sequelize) · [Dependencies](https://getfjell.com/architecture.html?language=python#part-lib-sequelize)

## Implementation details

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
- Related libraries · [types](https://github.com/fjellgrunn/python-types) · [core](https://github.com/fjellgrunn/python-core) · [validation](https://github.com/fjellgrunn/python-validation)
- The [component guide](https://getfjell.com/lib-sequelize.html) compares roles across languages. The [Python integration repository](https://github.com/fjellgrunn/python) assembles the components.
- Use the checkout with Git available. Source dependencies, when present, use reviewed Git revisions. This preview has no package-registry release.

[Agent instructions](AGENTS.md) · [Playbooks](docs/playbooks.md) · [Implementation status](https://getfjell.com/languages.html#row-lib-sequelize)
