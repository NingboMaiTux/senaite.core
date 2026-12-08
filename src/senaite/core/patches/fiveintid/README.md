# five.intid Patches

This package contains patches for `five.intid`.

## Key Reference

The module `keyreference` contains a patch for the class
`five.intid.keyreference.KeyReferenceToPersistent`, the adapter that provides
`IKeyReference` for persistent objects.

### Patches

The following methods are patched:

- `__init__`

### Reason

A key reference identifies an object by its oid. When the object has none yet,
`__init__` looks for a ZODB connection in the parents of the object and adds
the object to it.

portal_factory builds a transient object in a `TempFolder` and notifies its
creation whenever an add form of an Archetypes content needs to introspect a
schema. The sample add form does this on each of its requests, also on those
that only recalculate the form.

Several subscribers look up the intid of the object on these events, and each
lookup builds a key reference:

- `plone.app.linkintegrity.handlers.modifiedContent` on the created event,
  which also registers the object in the intid utility
- `senaite.core.subscribers.intid.drop_intid_for_temporary_object` on the
  added event, which unregisters it again
- `five.intid.intid.moveIntIdSubscriber` on the added event

The first of them adds the transient to the connection of the portal. This
turns a request that only reads into a write:

- the transient is stored together with its sub-objects, although nothing
  references it
- the BTrees of the intid utility are written, because the transient is
  registered and unregistered
- the write can conflict with the registrations done while real objects are
  created, e.g. when another user saves the sample add form at the same time

The patch raises `NotYet` for an object that is held by a `TempFolder` and has
not been added to a connection. This is the error a key reference raises for
an object that cannot be referenced yet. `plone.app.linkintegrity` and the
subscribers of `five.intid` handle it and skip the object.

### Notes

The methods `register` and `unregister` of the intid utility do not handle
`NotYet`:

- `senaite.core.subscribers.intid.drop_intid_for_temporary_object` does not
  ask for objects without an oid
- `senaite.core.api.delete_intid` skips the object, like the subscriber of
  `five.intid` for removed objects does
- `senaite.core.api.add_intid` raises `NotYet`, as it does for any other
  object that cannot be referenced yet

Objects that are already added to a connection are not affected, so that an
intid registered for a transient by other means can still be dropped.

The transients that were stored before stay in the database until it is packed
with garbage collection.
