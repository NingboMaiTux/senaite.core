# -*- coding: utf-8 -*-
"""Reconcile the import catalogs without clearing them or replacing their RIDs."""
import transaction
from Products.CMFCore.indexing import processQueue
from Products.CMFCore.utils import getToolByName
from bika.lims import logger


CATALOGS = ("senaite_catalog_setup", "senaite_catalog", "senaite_catalog_analysis")
INDEXED = object()  # Explicit adapter result; legacy/custom adapters default to reconciliation.


def index_created_setup_record(site, obj):
    """Index a new record after all its fields were set by api.create."""
    for name in CATALOGS:
        catalog = getToolByName(site, name)
        if catalog.is_obj_indexable(obj, catalog.get_portal_type(obj), catalog.get_mapped_types()):
            catalog._reindexObject(obj)


def refresh_import_catalogs(site):
    # Drain normal lifecycle indexing first, including moves and deletions.
    processQueue()
    catalogs = []
    for name in CATALOGS:
        catalog = getToolByName(site, name)
        catalogs.append((catalog, catalog.get_mapped_types(), set(catalog._catalog.uids.keys())))

    def refresh(obj, traversed_path):
        # Referring objects can have derived fields such as getMethodTitle.
        # Preserve their index/metadata semantics, even for third-party sheet adapters.
        path = None
        for catalog, mapped_types, missing in catalogs:
            if not catalog.supports_indexing(obj):
                continue
            if not catalog.is_obj_indexable(obj, catalog.get_portal_type(obj), mapped_types):
                continue
            if path is None:
                path = "/".join(obj.getPhysicalPath())
            catalog._reindexObject(obj, uid=path)
            missing.discard(path)
        if path is not None:
            refresh.count += 1
            if refresh.count % 500 == 0:
                transaction.savepoint(optimistic=True)
    refresh.count = 0

    site.ZopeFindAndApply(site, search_sub=True, apply_func=refresh)
    for catalog, mapped_types, missing in catalogs:
        for path in missing:
            catalog.uncatalog_object(path)
    logger.info("Setup import reconciled %d objects in one catalog traversal", refresh.count)
