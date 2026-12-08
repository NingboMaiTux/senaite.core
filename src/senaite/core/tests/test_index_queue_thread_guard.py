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

"""Tests for the indexing queue patch `senaite.core.patches.cmfcore.queue_tm`

The tests run the real indexing queue of Products.CMFCore with real threads
and transactions against a processor that only records what it is asked to
index. They need neither a site nor a database, e.g. with the interpreter of
an instance:

    cd src/senaite/core/tests
    interpreter -m unittest discover -p "test_index_queue_thread_guard.py" -v

The patch is loaded from the source tree this file belongs to, not from the
installed package, so that the same file can be run against any version of
the patch.
"""

import os
import sys
import threading
import time
import traceback
import unittest

try:
    import transaction
    from Products.CMFCore import indexing
    from Products.CMFCore.interfaces import IIndexQueueProcessor
    try:
        from zope.interface.registry import Components
    except ImportError:  # pragma: no cover
        from zope.component.registry import Components
except ImportError:  # pragma: no cover
    # plain Python without the SENAITE stack
    indexing = None

PATCH_PATH = os.path.abspath(os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    os.pardir, "patches", "cmfcore", "queue_tm.py"))

# seconds to wait for another thread before giving up
TIMEOUT = 10


def load_module(name, path):
    """Load a module by path (Python 3 or Python 2.7)
    """
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location(name, path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
        return module
    except (ImportError, AttributeError):
        import imp
        return imp.load_source(name, path)


class Item(object):
    """Stand-in for a content object
    """

    def __init__(self, name, blocks=False, fails=False, pause=0):
        self.name = name
        self.blocks = blocks
        self.fails = fails
        self.pause = pause

    def getPhysicalPath(self):
        return ("", self.name)


class RecordingProcessor(object):
    """Index queue processor that only records what it is asked to index
    """

    def __init__(self):
        self.indexed = []
        # set while an item that blocks is being indexed
        self.blocked = threading.Event()
        # lets the items that block continue
        self.release = threading.Event()
        # called once, from within the next indexing operation
        self.search_once = None

    def begin(self):
        pass

    def commit(self):
        pass

    def abort(self):
        pass

    def write(self, obj):
        search, self.search_once = self.search_once, None
        if search is not None:
            search()
        if obj.fails:
            raise RuntimeError(obj.name)
        if obj.blocks:
            self.blocked.set()
            self.release.wait(TIMEOUT)
        if obj.pause:
            time.sleep(obj.pause)
        self.indexed.append(obj.name)

    def index(self, obj, attributes=None):
        self.write(obj)

    def reindex(self, obj, attributes=None, update_metadata=1):
        self.write(obj)

    def unindex(self, obj):
        self.write(obj)


@unittest.skipIf(indexing is None, "Products.CMFCore is not available")
class TestIndexQueueThreadGuard(unittest.TestCase):
    """The re-entrancy guard of the indexing queue must be per thread
    """

    def setUp(self):
        self.saved_processing = indexing.processing
        self.saved_before_commit = indexing.QueueTM.__dict__["before_commit"]
        self.saved_get_site_manager = indexing.getSiteManager

        # what `configure.zcml` does on startup
        self.patch = load_module(
            "senaite_core_queue_tm_under_test", PATCH_PATH)
        indexing.QueueTM.before_commit = self.patch.before_commit

        # the queue shall only know our processor
        self.processor = RecordingProcessor()
        registry = Components("test_index_queue_thread_guard")
        registry.registerUtility(
            self.processor, IIndexQueueProcessor, name=u"recorder")
        indexing.getSiteManager = lambda context=None: registry

    def tearDown(self):
        self.processor.release.set()
        indexing.getSiteManager = self.saved_get_site_manager
        indexing.QueueTM.before_commit = self.saved_before_commit
        indexing.processing = self.saved_processing

    def run_threads(self, *targets):
        """Run each callable in a thread of its own and fail on any error
        """
        errors = []

        def guarded(target):
            def run():
                try:
                    target()
                except Exception:
                    errors.append(traceback.format_exc())
                    transaction.abort()
            return run

        threads = [threading.Thread(target=guarded(t)) for t in targets]
        for thread in threads:
            thread.daemon = True
            thread.start()
        for thread in threads:
            thread.join(TIMEOUT * 3)
        self.processor.release.set()
        alive = [thread.name for thread in threads if thread.is_alive()]
        self.assertEqual(alive, [], "threads did not finish")
        self.assertEqual(errors, [], "\n".join(errors))

    def commit(self, *items):
        """Reindex the items in a transaction of the current thread
        """
        transaction.begin()
        queue = indexing.getQueue()
        for item in items:
            queue.reindex(item)
        transaction.commit()

    def commit_when_blocked(self, *items):
        """Commit as soon as another thread is in the middle of indexing
        """
        try:
            self.assertTrue(self.processor.blocked.wait(TIMEOUT))
            self.commit(*items)
        finally:
            self.processor.release.set()

    def test_commit_while_another_thread_commits(self):
        """A commit must not drop its operations because another thread is
        processing its own queue in before_commit
        """
        def first():
            self.commit(Item("first", blocks=True))

        def second():
            self.commit_when_blocked(Item("second-1"), Item("second-2"))

        self.run_threads(first, second)
        self.assertEqual(
            sorted(self.processor.indexed), ["first", "second-1", "second-2"])

    def test_commit_while_another_thread_flushes(self):
        """A commit must not drop its operations because another thread is
        processing its own queue in the auto-flush of a catalog search
        """
        def first():
            transaction.begin()
            indexing.getQueue().reindex(Item("first", blocks=True))
            indexing.processQueue()
            transaction.commit()

        def second():
            self.commit_when_blocked(Item("second-1"), Item("second-2"))

        self.run_threads(first, second)
        self.assertEqual(
            sorted(self.processor.indexed), ["first", "second-1", "second-2"])

    def test_flush_while_another_thread_commits(self):
        """The auto-flush of a catalog search must not be skipped because
        another thread is processing its own queue
        """
        processed = []
        indexed = []

        def first():
            self.commit(Item("first", blocks=True))

        def second():
            try:
                self.assertTrue(self.processor.blocked.wait(TIMEOUT))
                transaction.begin()
                queue = indexing.getQueue()
                queue.reindex(Item("second-1"))
                queue.reindex(Item("second-2"))
                processed.append(indexing.processQueue())
                indexed.extend(self.processor.indexed)
                transaction.commit()
            finally:
                self.processor.release.set()

        self.run_threads(first, second)
        self.assertEqual(processed, [2])
        self.assertEqual(sorted(indexed), ["second-1", "second-2"])
        self.assertEqual(
            sorted(self.processor.indexed), ["first", "second-1", "second-2"])

    def test_search_while_indexing_does_not_index_twice(self):
        """A catalog search issued by a processor must not process the queue
        a second time (the reason why before_commit is patched at all)
        """
        def only():
            self.processor.search_once = indexing.processQueue
            self.commit(Item("one"), Item("two"))

        self.run_threads(only)
        self.assertEqual(sorted(self.processor.indexed), ["one", "two"])

    def test_reentrant_before_commit_keeps_pending_operations(self):
        """A re-entrant before_commit must leave the queue alone: its
        operations belong to the call that is processing it
        """
        def only():
            transaction.begin()
            queue = indexing.getQueue()
            queue.reindex(Item("one"))
            queue.reindex(Item("two"))
            # as if this thread was processing the queue further up the stack
            self.patch.processing.add(queue)
            try:
                indexing.QueueTM(queue).before_commit()
            finally:
                self.patch.processing.remove(queue)
            self.assertEqual(queue.length(), 2)
            self.assertEqual(self.processor.indexed, [])
            transaction.commit()

        self.run_threads(only)
        self.assertEqual(sorted(self.processor.indexed), ["one", "two"])

    def test_guard_is_released_when_processing_fails(self):
        """A failing processor must not leave the queue registered
        """
        def only():
            with self.assertRaises(RuntimeError):
                self.commit(Item("broken", fails=True))
            transaction.abort()
            self.assertNotIn(indexing.getQueue(), self.patch.processing)
            self.commit(Item("one"), Item("two"))

        self.run_threads(only)
        self.assertEqual(sorted(self.processor.indexed), ["one", "two"])

    def test_registry_is_per_thread_and_shared_with_cmfcore(self):
        """What one thread registers is invisible to the other threads, and
        `processQueue` of CMFCore uses the very same registry
        """
        self.assertTrue(indexing.processing is self.patch.processing)

        marker = object()
        seen = []
        added = threading.Event()
        checked = threading.Event()

        def first():
            self.patch.processing.add(marker)
            added.set()
            checked.wait(TIMEOUT)
            seen.append(("first", marker in self.patch.processing))
            self.patch.processing.remove(marker)
            # removing twice must not raise (called from `finally` blocks)
            self.patch.processing.remove(marker)

        def second():
            try:
                added.wait(TIMEOUT)
                seen.append(("second", marker in self.patch.processing))
            finally:
                checked.set()

        self.run_threads(first, second)
        self.assertEqual(sorted(seen), [("first", True), ("second", False)])

    def test_concurrent_commits_lose_nothing(self):
        """Many threads that commit at the same time index everything, once
        """
        threads, commits = 8, 40

        def worker(number):
            def run():
                for count in range(commits):
                    self.commit(
                        Item("%d-%d-a" % (number, count), pause=0.0005),
                        Item("%d-%d-b" % (number, count)))
            return run

        self.run_threads(*[worker(number) for number in range(threads)])

        expected = set()
        for number in range(threads):
            for count in range(commits):
                expected.add("%d-%d-a" % (number, count))
                expected.add("%d-%d-b" % (number, count))
        indexed = self.processor.indexed
        missing = expected - set(indexed)
        self.assertEqual(
            len(missing), 0, "%d of %d index operations were lost" % (
                len(missing), len(expected)))
        self.assertEqual(len(indexed), len(expected))


def test_suite():
    suite = unittest.TestSuite()
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(
        TestIndexQueueThreadGuard))
    return suite
