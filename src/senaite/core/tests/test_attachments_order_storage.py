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

"""Tests for the order of the attachments kept by
`senaite.core.browser.attachment.attachment.AttachmentsView`

The view keeps the order of the attachments in the annotations of its
context. Displaying the attachments must not create that storage: it would
make the first view of each sample write to the sample.

The tests run the view against a context that keeps its annotations in an
attribute, like the content types do. They need neither a site nor a
database, e.g. with the interpreter of an instance:

    cd src/senaite/core/tests
    interpreter -m unittest discover -p "test_attachments_order_storage.py" -v

The view is loaded from the source tree this file belongs to, not from the
installed package, so that the same file can be run against any version of
the view.
"""

import os
import sys
import unittest

try:
    import bika.lims  # noqa: the view imports its permissions and API
    from zope.annotation.attribute import AttributeAnnotations
except ImportError:  # pragma: no cover
    # plain Python without the SENAITE stack
    AttributeAnnotations = None

VIEW_PATH = os.path.abspath(os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    os.pardir, "browser", "attachment", "attachment.py"))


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


class Context(object):
    """Stand-in for a sample
    """


@unittest.skipIf(
    AttributeAnnotations is None, "The SENAITE stack is not available")
class TestAttachmentsOrderStorage(unittest.TestCase):
    """Reading the order of the attachments must not write to the context
    """

    def setUp(self):
        self.module = load_module(
            "senaite_core_attachment_view_under_test", VIEW_PATH)
        # the annotations adapter of the content types, without a registry
        self.module.IAnnotations = AttributeAnnotations
        self.context = Context()
        self.view = self.module.AttachmentsView(self.context, None)
        # two attachments of the context, in the order they were added
        self.view.get_attachments = lambda: [{"UID": "a"}, {"UID": "b"}]

    def get_storage(self):
        annotations = getattr(self.context, "__annotations__", {})
        return annotations.get(self.module.ATTACHMENTS_STORAGE)

    def get_sorted_uids(self):
        return [att["UID"] for att in self.view.get_sorted_attachments()]

    def test_reading_the_order_does_not_create_the_storage(self):
        self.assertEqual(self.view.get_attachments_order(), [])
        self.assertEqual(self.get_sorted_uids(), ["a", "b"])
        self.assertIsNone(self.get_storage())
        # nothing was written to the context at all
        self.assertFalse(hasattr(self.context, "__annotations__"))

    def test_order_is_remembered(self):
        self.view.set_attachments_order(["b", "a"])
        self.assertEqual(self.view.get_attachments_order(), ["b", "a"])
        self.assertEqual(self.get_sorted_uids(), ["b", "a"])
        self.assertIsNotNone(self.get_storage())

    def test_single_uid_is_appended(self):
        """A new attachment is added to the end of the order
        """
        self.view.set_attachments_order("b")
        self.assertEqual(self.view.get_attachments_order(), ["b"])
        self.view.set_attachments_order("a")
        self.assertEqual(self.view.get_attachments_order(), ["b", "a"])
        self.assertEqual(self.get_sorted_uids(), ["b", "a"])

    def test_storage_without_order(self):
        """A storage that exists does not need to hold an order
        """
        self.assertEqual(len(self.view.storage), 0)
        self.assertIsNotNone(self.get_storage())
        self.assertEqual(self.view.get_attachments_order(), [])
        self.assertEqual(self.get_sorted_uids(), ["a", "b"])

    def test_reading_the_order_does_not_restore_a_flushed_storage(self):
        self.view.set_attachments_order(["b", "a"])
        self.view.flush()
        self.assertEqual(self.view.get_attachments_order(), [])
        self.assertIsNone(self.get_storage())


def test_suite():
    suite = unittest.TestSuite()
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(
        TestAttachmentsOrderStorage))
    return suite
