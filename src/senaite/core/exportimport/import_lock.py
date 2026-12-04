# -*- coding: utf-8 -*-
"""One setup import per site through the end of its writing transaction."""
import hashlib
import struct
import threading

import transaction


class SetupImportBusy(Exception):
    """Another setup import still owns the site lock."""


_local_locks = {}
_local_guard = threading.Lock()


def acquire_import_lock(site):
    """Return a release function. PostgreSQL session locks span Zope workers."""
    path = u"/".join(site.getPhysicalPath())
    db = site._p_jar.db()
    adapter = getattr(db.storage, "_adapter", None)
    if adapter is not None and ".postgresql." in type(adapter).__module__:
        manager = adapter.connmanager
        conn, cursor = manager.open()
        try:
            digest = hashlib.sha256(("senaite.setupimport:" + path).encode("utf-8"))
            key = struct.unpack(">q", digest.digest()[:8])[0]
            cursor.execute("SELECT pg_try_advisory_lock(%s)", (key,))
            if not cursor.fetchone()[0]:
                raise SetupImportBusy("A setup data import is already running.")
            conn.commit()  # Session lock stays held, without an open transaction.
        except BaseException:
            manager.close(conn, cursor)
            raise
        return lambda: manager.close(conn, cursor)

    # FileStorage and the DemoStorage test harness use a single application process.
    with _local_guard:
        lock = _local_locks.setdefault((db.database_name, path), threading.Lock())
    if not lock.acquire(False):
        raise SetupImportBusy("A setup data import is already running.")
    return lock.release


def lock_import_transaction(site):
    release = acquire_import_lock(site)
    callbacks = [release]

    def unlock(*unused):
        if callbacks:
            callbacks.pop()()

    txn = transaction.get()
    txn.addAfterCommitHook(unlock)
    txn.addAfterAbortHook(unlock)
