# Contributing

Set up the bot with the [README](README.md) first.

## Pull requests

1. Branch from `production`. Outside contributors should fork.
2. Keep each pull request to one change.
3. Add a test for every fix or feature.
4. Open the pull request against `production`. It needs green CI and one
   approval from the maintainer.

## Never commit

- Tokens, passwords or `.env`. If you leak one, reset it straight away: deleting
  the commit is not enough.
- Databases, exports, logs, or images people posted. They contain user data.

If you find a security problem, contact the maintainer privately instead of
opening an issue.

## Code rules

- **Annotate every function**, both parameters and return type.
- **Import `sync_to_async` from `helpers.db`**, never from `asgiref.sync`. It
  reconnects after a database restart. Without it the bot once stayed broken for
  two days.
- **Don't block the event loop.** In an `async` function, run `requests`,
  `time.sleep` and other slow work through `asyncio.to_thread`, and give every
  request a `timeout`.
- **Use `logging`, not `print`.**
- **Catch specific exceptions**, not a bare `except:`.
- **Use timezone-aware datetimes.**
- **Commit the migration with the model change** (`python manage.py makemigrations`).

CI enforces all of these. Ruff ([ruff.toml](ruff.toml)) checks the rules, mypy
([mypy.ini](mypy.ini)) checks that the types are right, and the tests job fails on a
missing migration.

### Older files

Code written before these rules is exempted file by file in `ruff.toml` and
`mypy.ini`. When you
work on one of those files, fix what you touch and remove the exemptions that no
longer apply. Don't add new ones.

## Tests

Tests are in `storage/`, in `tests.py` and `test_*.py`. If a test calls anything that uses `helpers.db`,
use `TransactionTestCase` rather than `TestCase`. `helpers.db` closes the database
connection, which breaks `TestCase` on Postgres.

## Adding a command

1. Put the handler in `commands/`, and any database access in `helpers/`.
2. Route it in `on_message` in `main.py`, or register it with `@tree.command`.
3. Describe it in `commands/help.py` and in the README table.

## Dependencies

Pin packages in `requirements.txt` and rebuild the image. Dependabot opens update
pull requests weekly. `pytz` gets its own, because it contains the time zone data
that `,time` uses.
