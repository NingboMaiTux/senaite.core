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

from plone.registry.interfaces import IRegistry
from senaite.core import logger
from senaite.core.registry.schema import ISenaiteRegistry
from senaite.core.interfaces import ISenaiteRegistryFactory
from zope.annotation.interfaces import IAnnotations
from zope.component import getUtility
from zope.component import queryUtility
from zope.dottedname.resolve import resolve
from zope.globalrequest import getRequest
from zope.schema._bootstrapinterfaces import WrongType


def get_registry():
    """Returns the registry utility

    :returns: Registry object
    """
    return getUtility(IRegistry)


def get_registry_interfaces():
    """
    """
    registry = get_registry()

    interface_names = set(
        record.interfaceName for record in list(registry.records.values())
    )

    for name in interface_names:
        if not name:
            continue

        interface = None
        try:
            interface = resolve(name)
        except ImportError:
            # In case of leftover registry entries of uninstalled Products
            continue

        if interface.isOrExtends(ISenaiteRegistry):
            yield interface


# Request annotation key for the SENAITE registry interfaces found by the
# first lookup in the current request
_INTERFACES_CACHE_KEY = "senaite.core.registry.interfaces"


def _request_annotations():
    """Returns the annotations of the current request or None
    """
    request = getRequest()
    if request is None:
        return None
    return IAnnotations(request, None)


def _cached_registry_interfaces():
    """Returns the SENAITE registry interfaces, computed once per request

    Finding the interfaces walks every record of the registry (well over a
    thousand on a site with add-ons), while a single page can look up tens of
    records. Outside of a request the interfaces are computed on every call.

    :returns: tuple of (interfaces, from_cache)
    """
    annotations = _request_annotations()
    if annotations is not None:
        cached = annotations.get(_INTERFACES_CACHE_KEY)
        if cached is not None:
            return cached, True
    interfaces = list(get_registry_interfaces())
    if annotations is not None:
        annotations[_INTERFACES_CACHE_KEY] = interfaces
    return interfaces, False


def _lookup_record(registry, interfaces, name):
    """Returns a tuple of (found, value) for the record in the interfaces
    """
    for interface in interfaces:
        factory = queryUtility(ISenaiteRegistryFactory,
                               name=interface.__identifier__,
                               default=None)
        try:
            proxy = registry.forInterface(interface, factory=factory)
            return True, getattr(proxy, name)
        except (AttributeError, KeyError):
            pass
    return False, None


def get_registry_record(name, default=None):
    """Get SENAITE registry record
    """
    registry = get_registry()
    interfaces, from_cache = _cached_registry_interfaces()
    found, value = _lookup_record(registry, interfaces, name)
    if found:
        return value

    if from_cache:
        # Records might have been registered after the interfaces were cached
        # in this request (e.g. while installing or upgrading a profile)
        annotations = _request_annotations()
        if annotations is not None:
            annotations.pop(_INTERFACES_CACHE_KEY, None)
        interfaces, from_cache = _cached_registry_interfaces()
        found, value = _lookup_record(registry, interfaces, name)
        if found:
            return value

    interfaces = map(lambda i: i.__identifier__, get_registry_interfaces())
    logger.error("No registry record found for '{}' in interfaces '{}'. "
                 "Returning default value: '{}'. Upgrade step not run?"
                 .format(name, interfaces, default))

    return default


def set_registry_record(name, value):
    """Set SENAITE registry record
    """
    registry = get_registry()
    for interface in get_registry_interfaces():
        factory = queryUtility(ISenaiteRegistryFactory,
                               name=interface.__identifier__,
                               default=None)
        proxy = registry.forInterface(interface, factory=factory)
        try:
            getattr(proxy, name)
        except AttributeError:
            pass
        else:
            try:
                return setattr(proxy, name, value)
            except WrongType:
                field_type = None
                for field in interface.namesAndDescriptions():
                    if field[0] == name:
                        field_type = field[1]
                        break
                raise TypeError(
                    u"The value parameter for the field {name} needs to be "
                    u"{of_class} instead of {of_type}".format(
                        name=name,
                        of_class=str(field_type.__class__),
                        of_type=type(value),
                    ))

    raise NameError("No registry record found for name '{}'".format(name))
