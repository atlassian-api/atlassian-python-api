import asyncio
import threading
import time
from unittest.mock import MagicMock, patch

import pytest

from atlassian import AsyncClient, Jira
from atlassian.async_client import AsyncResultIterator
from atlassian.bitbucket.cloud.repositories import Repository
from atlassian.bitbucket.cloud.repositories.refs import Branch

REPO_URL = "https://api.bitbucket.org/2.0/repositories/ws/repo"


def _response(payload):
    response = MagicMock(status_code=200, text="{}")
    response.json.return_value = payload
    return response


def test_method_runs_in_worker_thread_and_returns_json():
    jira = Jira("https://jira.example.com")
    threads = []

    def request(**kwargs):
        threads.append(threading.current_thread())
        return _response({"key": "ABC-1"})

    async def main():
        async with AsyncClient(jira) as client:
            return await client.issue("ABC-1")

    with patch.object(jira._session, "request", side_effect=request):
        assert asyncio.run(main()) == {"key": "ABC-1"}
    assert threads and threads[0] is not threading.main_thread()


def test_event_loop_stays_responsive_and_calls_run_concurrently():
    jira = Jira("https://jira.example.com")

    def slow_request(**kwargs):
        time.sleep(0.2)
        return _response({"ok": True})

    async def main():
        client = AsyncClient(jira, max_workers=4)
        ticks = 0

        async def ticker():
            nonlocal ticks
            while True:
                await asyncio.sleep(0.01)
                ticks += 1

        tick_task = asyncio.create_task(ticker())
        started = time.monotonic()
        results = await asyncio.gather(*(client.issue(f"ABC-{i}") for i in range(4)))
        elapsed = time.monotonic() - started
        tick_task.cancel()
        await client.close()
        return results, elapsed, ticks

    with patch.object(jira._session, "request", side_effect=slow_request):
        results, elapsed, ticks = asyncio.run(main())
    assert results == [{"ok": True}] * 4
    assert elapsed < 0.6  # four 0.2 s requests in parallel, not 0.8 s in sequence
    assert ticks >= 5  # the loop kept running while requests were in flight


def test_paged_generator_becomes_async_iterator():
    repository = Repository({"type": "repository", "links": {"self": {"href": REPO_URL}}})
    branch = {"type": "branch", "name": "main", "target": {"hash": "a1"}, "links": {"self": {"href": "x"}}}
    pages = [
        _response({"values": [branch], "next": f"{REPO_URL}/refs/branches?page=2"}),
        _response({"values": [dict(branch, name="dev")]}),
    ]

    async def main():
        client = AsyncClient(repository)
        branches = await client.branches.each()
        assert isinstance(branches, AsyncResultIterator)
        return [item async for item in branches]

    with patch.object(repository.branches._session, "request", side_effect=pages) as request:
        items = asyncio.run(main())
    assert request.call_count == 2
    assert [b.name for b in items] == ["main", "dev"]
    # Items are wrapped client objects: their methods are awaitable too.
    assert all(isinstance(b, AsyncClient) and isinstance(b.sync_client, Branch) for b in items)


def test_to_list_and_plain_values():
    async def main():
        client = AsyncClient(MagicMock(spec=["gen", "url"], url="https://x"))
        client.sync_client.gen = lambda: (i for i in range(3))
        return client.url, await (await client.gen()).to_list()

    assert asyncio.run(main()) == ("https://x", [0, 1, 2])


def test_errors_propagate():
    jira = Jira("https://jira.example.com")

    async def main():
        await AsyncClient(jira).issue("ABC-1")

    with patch.object(jira, "get", side_effect=ValueError("boom")), pytest.raises(ValueError, match="boom"):
        asyncio.run(main())


def test_run_executes_a_function_with_the_sync_client():
    jira = Jira("https://jira.example.com")

    async def main():
        return await AsyncClient(jira).run(lambda sync: (threading.current_thread() is threading.main_thread(), sync))

    on_main_thread, sync = asyncio.run(main())
    assert not on_main_thread and sync is jira


def test_executor_and_max_workers_are_exclusive():
    with pytest.raises(ValueError):
        AsyncClient(Jira("https://jira.example.com"), executor=MagicMock(), max_workers=2)


def test_close_closes_session_and_owned_pool():
    jira = Jira("https://jira.example.com")

    async def main():
        client = AsyncClient(jira, max_workers=1)
        await client.close()
        return client

    with patch.object(jira, "close") as close:
        client = asyncio.run(main())
    close.assert_called_once_with()
    with pytest.raises(RuntimeError):
        client._runner.executor.submit(lambda: None)
