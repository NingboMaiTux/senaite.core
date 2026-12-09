# -*- coding: utf-8 -*-
#
# This file is part of SENAITE.CORE.
#
# SENAITE.CORE is free software: you can redistribute it and/or modify it under
# the terms of the GNU General Public License as published by the Free Software
# Foundation, version 2.
#
# This program is distributed in the hope that it will be useful, but WITHOUT
# ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS
# FOR A PARTICULAR PURPOSE. See the GNU General Public License for more
# details.
#
# You should have received a copy of the GNU General Public License along with
# this program; if not, write to the Free Software Foundation, Inc., 51
# Franklin Street, Fifth Floor, Boston, MA 02110-1301 USA.
#
# Copyright 2018-2025 by it's authors.
# Some rights reserved, see README and LICENSE.

from Acquisition import aq_base
from bika.lims.api import UID_RX
from ZODB.utils import z64
from zope.component.hooks import getSite


def has_temporary_id(path):
    """Returns whether any of the IDs of the path is a temporary ID

    Objects have a temporary ID (see `bika.lims.utils.tmpID`) from their
    creation until they are renamed, see `bika.lims.api.is_temporary`.
    """
    return any(UID_RX.match(name) for name in path.split("/"))


def get_object(path):
    """Returns the object the current site contains at the physical path

    The containers are walked down by ID, without acquisition, traversal
    hooks or security checks. Returns None if there is no such object.
    """
    site = getSite()
    if getattr(aq_base(site), "getPhysicalPath", None) is None:
        # no current site, or one that is not part of the object tree
        return None
    site_path = "/".join(site.getPhysicalPath())
    if not path.startswith(site_path + "/"):
        return None
    obj = site
    for name in path[len(site_path) + 1:].split("/"):
        if getattr(aq_base(obj), "_getOb", None) is None:
            return None
        obj = obj._getOb(name, None)
        if obj is None:
            return None
    return obj


def is_new(obj):
    """Returns whether the object is created by the current transaction

    An object has no serial until the transaction that creates it is
    committed, with or without savepoints in between. Only the state the
    object has in memory is looked at: a ghost is not loaded, and it is not
    taken for a new object.
    """
    obj = aq_base(obj)
    try:
        oid = obj._p_oid
        changed = obj._p_changed
        serial = obj._p_serial
    except AttributeError:
        # not persistent
        return False
    if oid is None:
        # not added to a connection yet
        return True
    if changed is None:
        # a ghost
        return False
    return serial == z64


# `plone.app.redirector.subscribers.objectMoved` records a redirect from the
# old to the new path whenever an object is moved or renamed, and one more for
# each of the objects it contains.
#
# Objects are created with a temporary ID and renamed right afterwards, which
# makes each creation write redirects nobody can follow: the temporary path
# only exists within the transaction that creates the object. The storage
# grows by one record for each object ever created (plus one for each object
# it contained when renamed, e.g. the analyses of a sample), and transactions
# that create objects at the same time conflict on the BTrees of the storage.
def add(self, old_path, new_path, now=None, manual=False):
    """Patched to not record the redirect from the temporary path of an
    object that is created by the current transaction
    """
    # The subscriber passes the paths only. Redirects that somebody asks for
    # are recorded as they are: those flagged as manual and those that come
    # with their date, e.g. when they are uploaded in the control panel.
    if not manual and now is None and has_temporary_id(old_path):
        # Objects may keep an ID that looks like a temporary one. Their old
        # path was reachable once they were committed.
        if is_new(get_object(new_path)):
            # Only redirects recorded with the temporary path as their
            # target can lead to it. Let the storage follow them up.
            if not self.redirects(old_path):
                return
    return self._old_add(old_path, new_path, now=now, manual=manual)
