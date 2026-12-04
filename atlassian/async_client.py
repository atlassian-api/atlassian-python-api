# coding=utf-8
"""Asyncio wrapper for the synchronous Atlassian clients.

``AsyncClient`` exposes every method of a client (``Jira``, ``Confluence``,
``Bitbucket``, ``JiraCloud``, the Bitbucket Cloud object model, ...) as a
coroutine. Each call runs the unchanged synchronous method in a worker
thread, so an asyncio application keeps serving other tasks while the HTTP
request is in flight.
"""

import asyncio
import contextvars
import functools
from collections.abc import Iterator
from concurrent.futures import Executor, ThreadPoolExecutor
from typing import Any, Callable, Optional

from .rest_client import AtlassianRestAPI

__all__ = ["AsyncClient", "AsyncResultIterator"]

_DONE = object()


def _next_item(iterator: Iterator) -> Any:
    # StopIteration cannot cross a Future boundary, so signal the end with a sentinel.
    return next(iterator, _DONE)


class _Runner:
    """Executes blocking calls for one AsyncClient tree; owns its executor if it created it."""

    def __init__(self, executor: Optional[Executor], max_workers: Optional[int]):
        if executor is not None and max_workers is not None:
            raise ValueError("Pass either executor or max_workers, not both")
        self._owns_executor = executor is None and max_workers is not None
        self.executor = (
            ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="atlassian-async")
            if self._owns_executor
            else executor
        )

    async def run(self, func: Callable, *args: Any, **kwargs: Any) -> Any:
        loop = asyncio.get_running_loop()
        call = functools.partial(contextvars.copy_context().run, func, *args, **kwargs)
        return await loop.run_in_executor(self.executor, call)

    def shutdown(self) -> None:
        if self._owns_executor and self.executor is not None:
            self.executor.shutdown(wait=False)


class AsyncResultIterator:
    """Async iterator over a paged result; each page request runs in a worker thread.

    Returned by awaiting a method that returns a generator or another iterator,
    for example ``await async_confluence.get_all_pages_from_space("KEY")``.
    """

    def __init__(self, iterator: Iterator, runner: _Runner):
        self._iterator = iterator
        self._runner = runner

    def __aiter__(self) -> "AsyncResultIterator":
        return self

    async def __anext__(self) -> Any:
        item = await self._runner.run(_next_item, self._iterator)
        if item is _DONE:
            raise StopAsyncIteration
        return _wrap(item, self._runner)

    async def to_list(self) -> list:
        """Collect every remaining item."""
        return [item async for item in self]


def _is_lazy_iterator(value: Any) -> bool:
    # Generators, itertools.islice, map, ... but not containers or text.
    return isinstance(value, Iterator) and not isinstance(value, (str, bytes, bytearray))


def _wrap(value: Any, runner: _Runner) -> Any:
    if isinstance(value, AtlassianRestAPI):
        return AsyncClient(value, _runner=runner)
    if _is_lazy_iterator(value):
        return AsyncResultIterator(value, runner)
    return value


class AsyncClient:
    """Asyncio interface for any synchronous Atlassian client.

    ``await`` any method of the wrapped client::

        jira = AsyncClient(Jira(url="https://jira.example.com", token="PAT"))
        issue = await jira.issue("ABC-1")

    - Methods returning a generator (paged results) return an
      :class:`AsyncResultIterator` once awaited: ``async for page in await ...``.
    - Client objects returned by methods or reached through attributes (for
      example the Bitbucket Cloud ``workspaces``) are wrapped as ``AsyncClient`` too.
    - Plain attributes and properties are read synchronously. Use :meth:`run`
      for a property that performs a request.

    :param client: The synchronous client to wrap.
    :param executor: OPTIONAL: Executor for the blocking calls. Defaults to the
        event loop's default executor.
    :param max_workers: OPTIONAL: Create a dedicated thread pool of this size;
        it bounds how many requests run at the same time. Mutually exclusive
        with ``executor``.
    """

    def __init__(
        self,
        client: Any,
        *,
        executor: Optional[Executor] = None,
        max_workers: Optional[int] = None,
        _runner: Optional[_Runner] = None,
    ):
        self._client = client
        self._runner = _runner or _Runner(executor, max_workers)
        self._is_root = _runner is None

    @property
    def sync_client(self) -> Any:
        """The wrapped synchronous client."""
        return self._client

    def __getattr__(self, name: str) -> Any:
        if name.startswith("__") or name in ("_client", "_runner", "_is_root"):
            # Not set yet (copy/pickle) or a dunder lookup: never forward to the client.
            raise AttributeError(name)
        attribute = getattr(self._client, name)
        if isinstance(attribute, AtlassianRestAPI):
            return AsyncClient(attribute, _runner=self._runner)
        if not callable(attribute):
            return attribute

        @functools.wraps(attribute)
        async def call(*args: Any, **kwargs: Any) -> Any:
            return await self.run(lambda _client: attribute(*args, **kwargs))

        return call

    async def run(self, func: Callable[[Any], Any]) -> Any:
        """Run ``func(sync_client)`` in a worker thread and return its (wrapped) result.

        Use it for several calls that belong together or for properties that
        perform a request, e.g. ``await async_pr.run(lambda pr: pr.has_conflict)``.
        """
        result = await self._runner.run(func, self._client)
        return _wrap(result, self._runner)

    async def close(self) -> None:
        """Close the wrapped client's HTTP session and the dedicated thread pool, if any."""
        if hasattr(self._client, "close"):
            await self._runner.run(self._client.close)
        if self._is_root:
            self._runner.shutdown()

    async def __aenter__(self) -> "AsyncClient":
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.close()

    def __repr__(self) -> str:
        return f"AsyncClient({self._client!r})"
