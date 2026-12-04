Asyncio
=======

The clients of this library are synchronous: every method blocks until
Jira, Confluence or Bitbucket answers. Calling them directly from a
coroutine stalls the whole event loop, so an asyncio service (FastAPI,
aiohttp, a Discord or Slack bot, ...) stops serving other requests while
it waits.

``AsyncClient`` wraps any client of the library and turns every method
into a coroutine. Each call runs the unchanged synchronous method in a
worker thread, and the event loop keeps running in the meantime.

.. code-block:: python

    import asyncio

    from atlassian import AsyncClient, Jira


    async def main():
        async with AsyncClient(Jira(url="https://jira.example.com", token="PAT")) as jira:
            issue = await jira.issue("ABC-1")
            print(issue["fields"]["summary"])


    asyncio.run(main())

How it works
------------

* ``AsyncClient(client)`` forwards attribute access to ``client``.
  Methods become coroutine functions with the same name, arguments and
  return value: ``await jira.issue("ABC-1")`` returns what
  ``jira.issue("ABC-1")`` returns.
* The call runs in a thread of an executor (see `Concurrency`_), so all
  library features keep working unchanged: authentication, retries and
  back-off, ``advanced_mode``, error handling.
* Exceptions raised by the method (``HTTPError``, ``ApiNotFoundError``,
  ``ValueError``, ...) are raised by the ``await``.
* It works with every client: ``Jira``, ``JiraCloud``, ``Confluence``,
  ``ConfluenceCloud``, ``Bitbucket``, the Bitbucket Cloud object model,
  ``ServiceDesk``, ``Bamboo``, ``Crowd``, ``Xray``, ``Tempo...`` and so on.

This is concurrency with threads, not native non-blocking I/O. It fits
services that make tens or hundreds of concurrent Atlassian requests. See
`Limitations`_ before using it for thousands.

Running requests concurrently
-----------------------------

``asyncio.gather`` runs several requests at the same time:

.. code-block:: python

    from atlassian import AsyncClient, Confluence

    confluence = AsyncClient(
        Confluence(url="https://confluence.example.com", token="PAT"),
        max_workers=8,
    )

    pages = await asyncio.gather(
        confluence.get_page_by_id("123", expand="body.storage"),
        confluence.get_page_by_id("456", expand="body.storage"),
        confluence.get_page_by_id("789", expand="body.storage"),
    )
    await confluence.close()

Paged results
-------------

Methods that return a generator, typically those following pagination,
return an ``AsyncResultIterator`` once awaited. Every step that needs the
next page runs in a worker thread:

.. code-block:: python

    pages = await confluence.get_all_pages_from_space("SPACE")
    async for page in pages:
        print(page["title"])

    # or collect everything
    pages = await (await confluence.get_all_pages_from_space("SPACE")).to_list()

Note the ``await`` before ``async for``: awaiting the method returns the
iterator, which is then consumed asynchronously.

Object models (Bitbucket Cloud and others)
------------------------------------------

Client objects are wrapped as well, whether they come from an attribute
or from the result of a method. The whole object model therefore stays
asynchronous:

.. code-block:: python

    from atlassian import AsyncClient
    from atlassian.bitbucket import Cloud

    cloud = AsyncClient(Cloud(username="me@example.com", password="API_TOKEN"))

    repository = await cloud.repositories.get("workspace", "repo")   # AsyncClient around Repository
    async for pull_request in await repository.pullrequests.each(state="OPEN"):
        print(pull_request.id, pull_request.title)                    # plain data: no await
        await pull_request.approve()                                  # request: await

Data attributes and properties are read synchronously, as they come from
data already loaded. The rule of thumb:

* **methods** (``pull_request.approve()``, ``repository.branches.each()``)
  are awaited;
* **attributes and properties** (``pull_request.title``, ``repository.slug``)
  are not.

A few properties perform a request when read, for example
``PullRequest.has_conflict`` in Bitbucket Cloud. Reading such a property
through ``AsyncClient`` would block the loop. Run it in a worker thread
with ``run``:

.. code-block:: python

    has_conflict = await pull_request.run(lambda pr: pr.has_conflict)

Several calls in one worker thread
----------------------------------

``run(func)`` calls ``func`` with the wrapped synchronous client in a
worker thread and returns its result. Use it to keep several dependent
calls together, or to call code that expects the synchronous client:

.. code-block:: python

    def move_to_done(jira, key):
        transitions = jira.get_issue_transitions(key)
        jira.set_issue_status(key, "Done")
        return transitions

    transitions = await async_jira.run(lambda jira: move_to_done(jira, "ABC-1"))

The synchronous client stays available as ``async_client.sync_client``.

Concurrency
-----------

By default the calls run in the event loop's default executor, a thread
pool that asyncio sizes as ``min(32, os.cpu_count() + 4)`` threads and
shares with every other ``run_in_executor`` call of the application.

``max_workers`` gives the client a dedicated pool of that size. This bounds
how many requests run against Atlassian at the same time, which helps to
stay below rate limits. A custom ``executor`` can be passed instead:

.. code-block:: python

    jira = AsyncClient(Jira(url, token="PAT"), max_workers=10)

    from concurrent.futures import ThreadPoolExecutor
    pool = ThreadPoolExecutor(max_workers=4)
    jira = AsyncClient(Jira(url, token="PAT"), executor=pool)

Objects reached through an ``AsyncClient`` (Bitbucket Cloud repositories,
pull requests, ...) share its executor.

Closing
-------

``await client.close()`` closes the HTTP session of the wrapped client and
shuts down a pool created through ``max_workers``. A pool passed as
``executor`` is left running, as it belongs to the caller. ``async with``
calls ``close`` automatically:

.. code-block:: python

    async with AsyncClient(Jira(url, token="PAT"), max_workers=8) as jira:
        ...

Limitations
-----------

* **Threads, not native async I/O.** Each request in flight occupies one
  thread. That is fine for tens or hundreds of concurrent requests, but not
  for thousands. The number of concurrent requests is limited by the pool
  size.
* **One HTTP session is shared by the threads.** A client uses one
  ``requests.Session``, which ``requests`` does not formally guarantee to be
  thread-safe. Ordinary concurrent requests work in practice. Do not change
  headers, cookies or authentication of the session while requests are
  running. If you need fully isolated sessions, create one client per
  worker.
* **Cancellation does not stop a request already sent.** Cancelling the
  awaiting task (for example with ``asyncio.wait_for``) returns control to
  the loop immediately, but the worker thread finishes the HTTP request,
  and its retries, in the background. Use the client's ``timeout`` argument
  to bound how long a request may take.
* **Retries sleep in the worker thread.** Back-off waits between retries
  occupy the thread, not the event loop.
* **Properties that perform requests** must be read through ``run``, see
  above.
