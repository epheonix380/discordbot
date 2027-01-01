"""Database access helpers that survive a Postgres restart.

Why this module exists
----------------------
The bot is a single long-running process. It never goes through Django's
HTTP request cycle, so Django's automatic "close obsolete/broken database
connections" hooks (which normally fire on request_started / request_finished)
NEVER run here.

Consequence, seen in production 2026-07-23: the host Postgres restarted, every
cached Django connection died, and because nothing ever reset them, EVERY query
raised `psycopg2.InterfaceError: connection already closed` -- forever. The
Discord gateway stayed connected (its heartbeat kept refreshing), so the
container looked "healthy" and the watchdog never restarted it. The bot was up
but functionally dead for ~2 days.

The fix
-------
Wrap every threaded DB helper so `close_old_connections()` runs immediately
before (and after) the ORM work, in the same worker thread that runs the query.
`close_old_connections()` drops any connection that is dead or past its max age,
forcing Django to reconnect on the next query. With `CONN_MAX_AGE = 0`
(see backend/settings.py) every connection is considered obsolete, so each call
gets a fresh, verified connection. A future Postgres restart now self-heals on
the next query instead of wedging the bot.

Usage
-----
This is a drop-in replacement for `asgiref.sync.sync_to_async`. Anywhere that
did:

    from asgiref.sync import sync_to_async

for database work, import from here instead:

    from helpers.db import sync_to_async

Both the bare `@sync_to_async` and the parameterised
`@sync_to_async(thread_sensitive=...)` forms work, as does the inline
`sync_to_async(func)(...)` call form.
"""

from collections.abc import Callable, Coroutine
from functools import wraps
from typing import Any, ParamSpec, TypeVar, overload

from asgiref.sync import sync_to_async as _asgiref_sync_to_async
from django.db import close_old_connections

P = ParamSpec("P")
R = TypeVar("R")


def _guard(fn: Callable[P, R]) -> Callable[P, R]:
    @wraps(fn)
    def guarded(*args: P.args, **kwargs: P.kwargs) -> R:
        # Runs inside the sync executor thread, the same thread the ORM query
        # runs in, so it operates on that thread's connection.
        close_old_connections()
        try:
            return fn(*args, **kwargs)
        finally:
            close_old_connections()

    return guarded


def sync_db(func: Callable[P, R]) -> Callable[P, R]:
    """Same connection guard, for code that is ALREADY on a worker thread.

    `sync_to_async` is for coroutines hopping into the ORM. Some callers are
    plain synchronous code running off the event loop -- e.g. the token provider
    that music/librespot_process.py calls from its supervisor thread -- and they
    need the identical close_old_connections() guard without the async wrapper.
    """
    return _guard(func)


@overload
def sync_to_async(
    func: Callable[P, R], *, thread_sensitive: bool = True
) -> Callable[P, Coroutine[Any, Any, R]]: ...


@overload
def sync_to_async(
    func: None = None, *, thread_sensitive: bool = True
) -> Callable[[Callable[P, R]], Callable[P, Coroutine[Any, Any, R]]]: ...


def sync_to_async(
    func: Callable[P, R] | None = None, *, thread_sensitive: bool = True
) -> (
    Callable[P, Coroutine[Any, Any, R]]
    | Callable[[Callable[P, R]], Callable[P, Coroutine[Any, Any, R]]]
):
    """Resilient stand-in for asgiref.sync.sync_to_async for DB work."""

    def decorator(fn: Callable[P, R]) -> Callable[P, Coroutine[Any, Any, R]]:
        return _asgiref_sync_to_async(_guard(fn), thread_sensitive=thread_sensitive)

    if func is not None:
        # Used as `@sync_to_async` or `sync_to_async(fn)`.
        return decorator(func)
    # Used as `@sync_to_async(thread_sensitive=...)`.
    return decorator
