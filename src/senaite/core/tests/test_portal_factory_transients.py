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

"""Tests for the handling of portal_factory transients

portal_factory builds a transient object in a `TempFolder` whenever an add
form of an Archetypes content is displayed. Looking up the intid of that
transient must not add it to the ZODB connection, see the patch
`senaite.core.patches.fiveintid.keyreference` and the subscriber
`senaite.core.subscribers.intid`.

The tests use a real ZODB (in memory), the real key reference, intid utility
and subscribers of five.intid and the real intid lookup of
plone.app.linkintegrity. They need no site, e.g. with the interpreter of an
instance:

    cd src/senaite/core/tests
    interpreter -m unittest discover -p "test_portal_factory_transients.py" -v

The modules under test are loaded from the source tree this file belongs to,
not from the installed package, so that the same file can be run against any
version of them.
"""

import os
import sys
import unittest

try:
    import senaite.core  # noqa: the subscriber imports its logger
    import transaction
    import ZODB
    from Acquisition import aq_base
    from five.intid import intid as fi_intid
    from five.intid import keyreference as fi_keyreference
    from OFS.Folder import Folder
    from OFS.interfaces import IApplication
    from OFS.SimpleItem import SimpleItem
    from persistent.interfaces import IPersistent
    from plone.app.linkintegrity.utils import ensure_intid
    from ZODB.DemoStorage import DemoStorage
    from ZODB.interfaces import IConnection
    from zope.component import getGlobalSiteManager
    from zope.component import hooks
    from zope.interface import alsoProvides
    from zope.intid.interfaces import IIntIds
    from zope.keyreference.interfaces import IKeyReference
    from zope.keyreference.interfaces import NotYet
    from zope.lifecycleevent import ObjectAddedEvent
    try:
        from zope.interface.registry import Components
    except ImportError:  # pragma: no cover
        from zope.component.registry import Components
except ImportError:  # pragma: no cover
    # plain Python without the SENAITE stack
    ZODB = None
    Folder = SimpleItem = object

CORE_PATH = os.path.abspath(os.path.join(
    os.path.dirname(os.path.abspath(__file__)), os.pardir))
PATCH_PATH = os.path.join(CORE_PATH, "patches", "fiveintid", "keyreference.py")
SUBSCRIBER_PATH = os.path.join(CORE_PATH, "subscribers", "intid.py")
API_PATH = os.path.join(CORE_PATH, "api", "__init__.py")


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


def unpatched(klass, name):
    """Returns the method of the class as it was before any patch
    """
    method = klass.__dict__.get("_old_%s" % name, klass.__dict__[name])
    return getattr(method, "__func__", method)


class Content(SimpleItem):
    """Stand-in for a content object
    """

    def __init__(self, id):
        self.id = id


class TempFolder(Folder):
    """Stand-in for the temporary folder of portal_factory
    """
    meta_type = "TempFolder"


class Site(object):
    """Makes a component registry the current one
    """

    def __init__(self, registry):
        self.registry = registry

    def getSiteManager(self):
        return self.registry


@unittest.skipIf(ZODB is None, "The SENAITE stack is not available")
class TestPortalFactoryTransients(unittest.TestCase):
    """Looking up the intid of a transient must not make a request write
    """

    def setUp(self):
        self.patch = load_module(
            "senaite_core_fiveintid_keyreference_under_test", PATCH_PATH)
        self.subscriber = load_module(
            "senaite_core_subscribers_intid_under_test", SUBSCRIBER_PATH)
        self.api = load_module("senaite_core_api_under_test", API_PATH)

        # what `configure.zcml` does on startup
        klass = fi_keyreference.KeyReferenceToPersistent
        self.saved = dict(
            (name, klass.__dict__[name])
            for name in ("__init__", "_old___init__")
            if name in klass.__dict__)
        self.original_init = unpatched(klass, "__init__")
        klass._old___init__ = self.original_init
        klass.__init__ = self.patch.init_key_reference

        # a database that holds a portal and its intid utility
        transaction.abort()
        self.db = ZODB.DB(DemoStorage())
        self.conn = self.db.open()
        app = Folder("")
        alsoProvides(app, IApplication)
        app._setOb("portal", Folder("portal"))
        app._setOb("intids", fi_intid.IntIds())
        self.conn.root()["app"] = app
        transaction.commit()
        self.portal = app.portal
        self.intids = app.intids

        # the components five.intid registers, in a registry of our own
        registry = Components(
            "test_portal_factory_transients",
            bases=(getGlobalSiteManager(), ))
        registry.registerAdapter(
            fi_keyreference.connectionOfPersistent,
            (IPersistent, ), IConnection)
        registry.registerAdapter(klass, (IPersistent, ), IKeyReference)
        registry.registerUtility(self.intids, IIntIds)
        hooks.setHooks()
        self.saved_site = hooks.getSite()
        hooks.setSite(Site(registry))

    def tearDown(self):
        transaction.abort()
        hooks.setSite(self.saved_site)
        self.conn.close()
        self.db.close()
        klass = fi_keyreference.KeyReferenceToPersistent
        for name in ("__init__", "_old___init__"):
            if name in self.saved:
                setattr(klass, name, self.saved[name])
            else:
                delattr(klass, name)

    def new_transient(self):
        """Returns a new object the way portal_factory holds it: in a
        temporary folder that is not stored itself
        """
        folder = TempFolder("Content").__of__(self.portal)
        folder._setOb("new", Content("new"))
        return folder._getOb("new")

    def new_content(self):
        """Returns a new object in a folder of the database
        """
        self.portal._setOb("real", Content("real"))
        return self.portal._getOb("real")

    def added(self, obj):
        """Returns the event notified when the object is created
        """
        return ObjectAddedEvent(obj, obj.aq_parent, obj.getId())

    def assertNotStored(self, obj):
        """The object is not added to the connection and a commit does not
        write anything
        """
        self.assertIsNone(aq_base(obj)._p_jar)
        self.assertIsNone(aq_base(obj)._p_oid)
        before = self.db.storage.lastTransaction()
        transaction.commit()
        self.assertEqual(self.db.storage.lastTransaction(), before)

    def test_original_key_reference_adds_transient_to_connection(self):
        """The reason for the patch: building a key reference adds an object
        without oid to the connection found in its parents
        """
        klass = fi_keyreference.KeyReferenceToPersistent
        klass.__init__ = self.original_init
        transient = self.new_transient()
        IKeyReference(transient)
        self.assertIs(aq_base(transient)._p_jar, self.conn)

    def test_key_reference_is_refused_for_transient(self):
        transient = self.new_transient()
        with self.assertRaises(NotYet):
            IKeyReference(transient)
        self.assertNotStored(transient)

    def test_key_reference_is_kept_for_stored_transient(self):
        """A transient that is in the connection anyhow can be referenced,
        so that its intid can be dropped
        """
        transient = self.new_transient()
        self.conn.add(aq_base(transient))
        key = IKeyReference(transient)
        self.assertEqual(key.oid, aq_base(transient)._p_oid)

    def test_key_reference_is_kept_for_new_content(self):
        """New objects of a regular folder are referenced as before
        """
        content = self.new_content()
        key = IKeyReference(content)
        self.assertIs(aq_base(content)._p_jar, self.conn)
        self.assertEqual(key.oid, aq_base(content)._p_oid)

    def test_intid_utility_leaves_transient_alone(self):
        transient = self.new_transient()
        self.assertIsNone(self.intids.queryId(transient))
        with self.assertRaises(KeyError):
            self.intids.getId(transient)
        self.assertEqual(len(self.intids.ids), 0)
        self.assertNotStored(transient)

    def test_link_integrity_leaves_transient_alone(self):
        """plone.app.linkintegrity registers the objects it is notified
        about, unless they cannot be referenced yet
        """
        transient = self.new_transient()
        self.assertIsNone(ensure_intid(transient, self.intids))
        self.assertEqual(len(self.intids.ids), 0)
        self.assertNotStored(transient)

    def test_link_integrity_registers_new_content(self):
        content = self.new_content()
        uid = ensure_intid(content, self.intids)
        self.assertIsNotNone(uid)
        self.assertEqual(self.intids.getId(content), uid)

    def test_five_intid_subscribers_leave_transient_alone(self):
        transient = self.new_transient()
        event = self.added(transient)
        fi_intid.addIntIdSubscriber(transient, event)
        fi_intid.moveIntIdSubscriber(transient, event)
        self.assertEqual(len(self.intids.ids), 0)
        self.assertNotStored(transient)

    def test_five_intid_subscribers_register_new_content(self):
        content = self.new_content()
        event = self.added(content)
        fi_intid.addIntIdSubscriber(content, event)
        fi_intid.moveIntIdSubscriber(content, event)
        self.assertIsNotNone(self.intids.queryId(content))

    def test_subscriber_does_not_look_up_transient(self):
        """The intid utility does not handle objects that cannot be
        referenced yet, the subscriber must not ask it for them
        """
        transient = self.new_transient()
        with self.assertRaises(NotYet):
            self.intids.unregister(transient)
        self.subscriber.drop_intid_for_temporary_object(
            transient, self.added(transient))
        self.assertNotStored(transient)

    def test_subscriber_drops_intid_of_stored_transient(self):
        transient = self.new_transient()
        self.conn.add(aq_base(transient))
        uid = self.intids.register(transient)
        self.assertEqual(self.intids.queryId(transient), uid)
        self.subscriber.drop_intid_for_temporary_object(
            transient, self.added(transient))
        self.assertIsNone(self.intids.queryId(transient))
        self.assertEqual(len(self.intids.ids), 0)
        self.assertEqual(len(self.intids.refs), 0)

    def test_subscriber_ignores_stored_transient_without_intid(self):
        transient = self.new_transient()
        self.conn.add(aq_base(transient))
        self.subscriber.drop_intid_for_temporary_object(
            transient, self.added(transient))
        self.assertIsNone(self.intids.queryId(transient))

    def test_subscriber_keeps_intid_of_content(self):
        content = self.new_content()
        uid = self.intids.register(content)
        self.subscriber.drop_intid_for_temporary_object(
            content, self.added(content))
        self.assertEqual(self.intids.queryId(content), uid)

    def test_api_delete_intid_ignores_transient(self):
        """An object that cannot be referenced yet has no intid to drop.
        The subscriber of five.intid for removed objects skips it as well
        """
        transient = self.new_transient()
        fi_intid.removeIntIdSubscriber(transient, self.added(transient))
        self.api.delete_intid(transient)
        self.assertEqual(len(self.intids.ids), 0)
        self.assertNotStored(transient)

    def test_api_delete_intid_drops_intid_of_content(self):
        content = self.new_content()
        self.intids.register(content)
        self.assertIsNotNone(self.intids.queryId(content))
        self.api.delete_intid(content)
        self.assertIsNone(self.intids.queryId(content))
        self.assertEqual(len(self.intids.ids), 0)
        self.assertEqual(len(self.intids.refs), 0)
        # nothing to do when the object is not registered
        self.api.delete_intid(content)

    def test_api_add_intid_refuses_transient(self):
        """A transient gets its intid when it is added to a folder of the
        database. Until then it cannot be registered, as any other object
        that cannot be referenced yet
        """
        transient = self.new_transient()
        with self.assertRaises(NotYet):
            self.api.add_intid(transient)
        self.assertEqual(len(self.intids.ids), 0)
        self.assertNotStored(transient)

    def test_api_add_intid_registers_content(self):
        content = self.new_content()
        uid = self.api.add_intid(content)
        self.assertIsNotNone(uid)
        self.assertEqual(self.intids.queryId(content), uid)
        self.assertEqual(self.api.add_intid(content), uid)


def test_suite():
    suite = unittest.TestSuite()
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(
        TestPortalFactoryTransients))
    return suite
