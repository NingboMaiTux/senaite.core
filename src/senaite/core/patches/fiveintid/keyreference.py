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
from Acquisition import aq_inner
from Acquisition import aq_parent
from zope.keyreference.interfaces import NotYet


def is_unattached_factory_transient(obj):
    """Returns whether the object is held by a `TempFolder` of portal_factory
    and has not been added to a ZODB connection
    """
    if getattr(aq_base(obj), "_p_oid", None) is not None:
        return False
    parent = aq_parent(aq_inner(obj))
    if parent is None:
        return False
    return getattr(aq_base(parent), "meta_type", "") == "TempFolder"


# A key reference identifies an object by its oid. When the object has none
# yet, the key reference of five.intid looks for a connection in the parents
# of the object and adds the object to it.
#
# portal_factory builds a transient object in a `TempFolder` whenever an add
# form of an Archetypes content needs to introspect a schema, and notifies its
# creation. Subscribers that look up the intid of the transient make it be
# added to the connection of the portal, and with that a request that only
# reads stores the transient, although nothing references it.
def init_key_reference(self, wrapped_obj):
    """Patched to not add portal_factory transients to the ZODB connection
    """
    if is_unattached_factory_transient(wrapped_obj):
        raise NotYet(wrapped_obj)
    self._old___init__(wrapped_obj)
