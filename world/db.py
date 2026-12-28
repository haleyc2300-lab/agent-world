"""
Run Django ORM work from either sync or async callers.
"""
import asyncio
from concurrent.futures import ThreadPoolExecutor

from django.db import close_old_connections, connection

_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="agentworld-db")


def run_db(fn, *args, **kwargs):
    """
    Call fn and return its result. Django refuses ORM calls on a thread with a
    running event loop, so those are handed to a worker thread. The caller
    blocks until done, so in-memory state is never touched concurrently.
    """
    def call():
        # Closing inside a transaction would throw its writes away
        if not connection.in_atomic_block:
            close_old_connections()
        return fn(*args, **kwargs)

    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return call()
    return _executor.submit(call).result()
