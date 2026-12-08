# -*- coding: utf-8 -*-
#
# This file is part of SENAITE.CORE.
#
# SENAITE.CORE is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, version 2.
#
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU
# General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program; if not, write to the Free Software
# Foundation, Inc., 51 Franklin Street, Fifth Floor, Boston,
# MA 02110-1301 USA.
#
# Copyright 2018-2025 by it's authors.
# Some rights reserved, see README and LICENSE.

import threading

from Products.CMFCore import indexing


class ThreadLocalProcessing(threading.local):
    """Per-thread replacement for `Products.CMFCore.indexing.processing`

    CMFCore remembers the queues that are being processed in a module-global
    `set`. However, `getQueue()` hands out one and the same `IndexQueue`
    object to every thread (a `threading.local`: same identity, per-thread
    contents), so that membership in the set does not mean "this thread is
    processing its queue", but "some thread of this process is".

    Keeping the registry per thread turns the guard into what it is meant to
    be: a re-entrancy guard for the current thread.
    """

    def __init__(self):
        self.queues = set()

    def __contains__(self, queue):
        return queue in self.queues

    def __iter__(self):
        return iter(self.queues)

    def __len__(self):
        return len(self.queues)

    def add(self, queue):
        self.queues.add(queue)

    def remove(self, queue):
        # called from `finally` blocks: must not raise
        self.queues.discard(queue)

    discard = remove


#: The index queues that are being processed, per thread
processing = ThreadLocalProcessing()

# `Products.CMFCore.indexing.processQueue` looks up `processing` in its module
# on each call. Sharing the registry with it makes the auto-flush that runs
# before each catalog search honor the guard of `before_commit` below, and no
# longer skips the flush only because another thread processes its own queue.
indexing.processing = processing


def before_commit(self):
    """Patched before_commit with a per-thread re-entrancy guard.

    The original QueueTM.before_commit calls queue.process() without
    adding the queue to the `processing` registry. This allows recursive
    calls to processQueue() (triggered by catalog queries inside
    processors) to re-enter process(), causing double indexing and
    UUIDIndex errors.

    This patch adds the guard that processQueue() uses, but per thread (see
    `ThreadLocalProcessing`). With the process-wide set of CMFCore, a
    transaction that was committed while another thread was processing its
    queue skipped the processing and dropped its own pending operations: the
    objects were stored, but the catalogs were never updated.
    """
    queue = self.queue
    if queue in processing:
        # Re-entrant call: this thread is already processing the queue further
        # up the stack and clears it when done. The pending operations are
        # not ours to drop.
        return
    processing.add(queue)
    try:
        queue.process()
    finally:
        processing.remove(queue)
    queue.clear()
