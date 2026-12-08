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

from bika.lims.api import UID_RX


def has_temporary_id(path):
    """Returns whether any of the IDs of the path is a temporary ID

    Objects have a temporary ID (see `bika.lims.utils.tmpID`) from their
    creation until they are renamed, see `bika.lims.api.is_temporary`.
    """
    return any(UID_RX.match(name) for name in path.split("/"))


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
    """Patched to not record automatic redirects from temporary paths
    """
    if not manual and has_temporary_id(old_path):
        # Only redirects recorded with the temporary path as their target
        # can lead to it. Let the storage follow them up in that case.
        if not self.redirects(old_path):
            return
    return self._old_add(old_path, new_path, now=now, manual=manual)
