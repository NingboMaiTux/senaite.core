# CMFCore Patches

This package contains patches for `Products.CMFCore`.

## Portal Catalog Processor

The module `portal_catalog_processor` contains patches for the class
`Products.CMFCore.indexing.PortalCatalogProcessor` which is registered as the
default `IIndexQueueProcessor` utility for the `portal_catalog`.


### Patches

The following methods are patched:

- `index`
- `unindex`
- `reindex`

### Reason

The patches ensure that AT based SENAITE content types are not additionally
indexed in `portal_catalog` if they have a primary catalog assigned, e.g.
Samples -> `senaite_catalog_sample`.

### Notes

Currently, we only keep the root folders like `Clients`, `Methods`, `Samples` etc. in `portal_catalog`.

`index_in_portal_catalog` skips an object whose `portal_type` is missing.
`manage_renameObject` detaches the object from its container while it runs, so
acquisition cannot resolve `portal_type` for the duration, and anything
issuing a catalog search inside that window flushes the indexing queue through
here. Raising there aborts the GenericSetup `content` import step, and
indexing anyway only moves the failure downstream to the metadata columns,
which need the schema the missing type would have named. The rename queues a
fresh index request once the object is back in its container.


## Indexing Queue

The module `queue_tm` contains a patch for the class
`Products.CMFCore.indexing.QueueTM`, the transaction hook that processes the
indexing queue right before a transaction is committed, and a replacement for
the module-global `Products.CMFCore.indexing.processing`.

### Patches

The following methods are patched:

- `before_commit`

In addition, importing the module replaces `Products.CMFCore.indexing.processing`
(a plain `set`) with an instance of `ThreadLocalProcessing`.

### Reason

`before_commit` processes the queue without registering it in `processing`.
A catalog search issued by a processor while the queue is processed then
flushes the same queue again through `processQueue`, which indexes objects
twice and can raise UUIDIndex errors. The patch registers the queue for the
duration of the processing.

The registry has to be per thread. `getQueue()` returns the same
`threading.local` object in every thread, so a module-global `set` cannot
tell the threads apart. With it, a transaction that was committed while
another thread of the same process was processing its queue (in its own
commit, or in the auto-flush before a catalog search) skipped the processing
and cleared its pending operations: the commit succeeded without an error,
the objects were stored, but they were missing from the catalogs or kept an
outdated state there. It only took two overlapping requests in one instance.

### Notes

`processQueue` is not patched, because other modules import the function by
name. It looks up `processing` in its module on each call instead, which is
why the registry is replaced there. This also keeps a thread from skipping
its auto-flush while another thread processes its own queue.

A re-entrant `before_commit` returns without clearing the queue: the pending
operations belong to the call further up the stack.

The test `test_index_queue_thread_guard` covers the cases above with the
real queue of CMFCore and several threads.


## Workflow Tool

The modules `workflowtool` contains patches for the class `Products.CMFCore.WorkflowTool.WorkflowTool`,
which provides workflow related methods like e.g. the `doActionFor` method to
transition from one workflow state to the other.

### Patches

The following methods are patched:

- `_reindexWorkflowVariables`

### Reason

Please see docstring and https://github.com/senaite/senaite.core/pull/2593 for details.

### Notes

Removing this patch made the test `WorkflowAnalysisUnassign` fail, which is an unexpected side-effect.

TODO: We need to investigate the reason of this behavior!


## Content Export/Import

The module `exportimport_content` contains a patch for the class
`Products.CMFCore.exportimport.content.FolderishDAVAwareFileAdapter`, the
adapter `StructureFolderWalkingAdapter` uses to serialize a folder through
WebDAV during the GenericSetup `content` export step.

### Patches

The following methods are patched:

- `export`

### Reason

Archetypes folders decline WebDAV marshalling: `BaseFolder.__dav_marshall__`
is `False`, so `WebDAVSupport.collection_check` raises. CMFCore anticipates
this and falls back to writing a plain `.properties` file, but it catches
`zope.publisher.interfaces.http.MethodNotAllowed` while Archetypes raises
`zExceptions.MethodNotAllowed`. The two classes are unrelated, so the fallback
never fires and the exception escapes to the publisher, aborting the whole
`content` step -- which is what makes "Export all steps" fail in portal_setup.

The patch translates the exception into the class CMFCore actually catches.

### Notes

Only the folderish adapter is patched. Its base `DAVAwareFileAdapter`
serializes non-folderish content elsewhere and must keep raising the HTTP
exception unchanged.
