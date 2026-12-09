# Redirector Patches

This package contains patches for `plone.app.redirector`.

## Redirection Storage

The module `storage` contains a patch for the class
`plone.app.redirector.storage.RedirectionStorage`, the utility that keeps the
redirects from old to new paths.

### Patches

The following methods are patched:

- `add`

### Reason

`plone.app.redirector.subscribers.objectMoved` records a redirect from the old
to the new path whenever an object is moved or renamed, and one more for each
of the objects it contains.

Objects are created with a temporary ID and renamed right afterwards, see
`bika.lims.utils.tmpID` and `bika.lims.api.is_temporary`. Each creation
therefore records redirects that nobody can follow, because the temporary path
only exists within the transaction that creates the object:

- the storage grows by one record for each object ever created, plus one for
  each object it contained when it was renamed, e.g. the analyses of a sample
- transactions that create objects at the same time conflict on the BTrees of
  the storage and have to be retried

The subscriber itself skips the objects created through portal_factory for
the same reason.

The patch does not record the redirect the subscriber reports when:

- the old path contains a temporary ID, and
- the object at the new path is created by the current transaction, i.e. it
  has never been committed, and
- no redirect leads to the old path

All other redirects are recorded as before.

### Notes

An object may keep an ID that looks like a temporary one, e.g. when it is
created with such an ID and not renamed. Once it is committed, it is handled
like any other object: a redirect is recorded when the object, or an object
inside of it, is renamed or moved.

Whether an object is new is told from the state it has in memory: an object
has no serial until the transaction that creates it is committed, with or
without savepoints in between. The redirect is recorded whenever this cannot
be told, i.e. when there is no object at the new path inside the current site
or when the object is not loaded.

The subscriber passes the paths only. Redirects that are flagged as manual or
come with their date are recorded as they are, e.g. those added or uploaded
in the control panel.

A redirect that was recorded with a temporary path as its target is still
followed up when the object gets its final ID.

`RedirectionStorage.__setitem__` is an alias of the original `add` and is not
patched.

The redirects that were recorded before are not removed.
