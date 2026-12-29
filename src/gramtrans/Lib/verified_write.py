"""Verified writes (class-wide ratchet R6, issues #837-#873 family).

The hourly slice family this ends: a collection ``Add`` (or multistring
write) that silently no-ops -- returns normally, member absent -- was
counted/reported as landed. Each slice added a bespoke read-back at one
site. This module is the one seam every such write goes through:

- perform the write, catching the caller's expected failure types;
- read back membership/presence (identity or GUID -- real LCM/COM
  wrappers are not guaranteed to be the same Python instance across
  accessor calls);
- success only when the read-back confirms. A write that raised but
  landed is success (logged); a write that returned normally but did
  not land is failure with a ``WRITE_FAILED``-ready detail string the
  caller routes to its own drop/skip sink.

``tests/unit/test_ratchet_verified_write.py`` fences the class: no raw
``.Add(``/``.Insert(`` call may exist in ``src/gramtrans`` outside this
module except allowlisted bespoke-verified sites, so a new unverified
write breaks CI in the PR that introduces it instead of becoming the
next slice. The scalar extension below (``verified_setattr`` /
``verified_set_string``, issues #878-#884) is fenced the same way by
``tests/unit/test_ratchet_verified_scalar_write.py``.
"""

from __future__ import annotations

import logging

_log = logging.getLogger("gramtrans.Lib.verified_write")


def guid_of(obj) -> str:
    """Lower-cased GUID string for an LCM object / wrapper / fake.

    Mirrors ``categories._guid_str_from``: raw LCM via ICmObject cast,
    flexicon wrapper via ``._obj``, then ``.guid``/``.Guid`` attributes.
    Returns ``""`` when no GUID is extractable (identity matching in
    :func:`collection_contains` still applies).
    """
    if obj is None or isinstance(obj, (bool, int, float, str, bytes)):
        return ""  # primitives have no GUID; never cast them
    try:
        from SIL.LCModel import ICmObject  # lazy -- absent in unit tests
    except Exception:
        ICmObject = None
    if ICmObject is not None:
        try:
            return str(ICmObject(obj).Guid).lower()
        except Exception:
            pass
        inner = getattr(obj, "_obj", None)
        if inner is not None:
            try:
                return str(ICmObject(inner).Guid).lower()
            except Exception:
                pass
    for attr in ("guid", "Guid"):
        val = getattr(obj, attr, None)
        if val:
            return str(val).lower()
    return ""


def _members(coll):
    """Best-effort member list for an LCM collection or test double.

    Real LCM collections iterate. Some fakes/sequence doubles expose an
    ``items``/``added`` backing list or are only indexable; a collection
    that iterates empty but records ``added`` is read from there.
    Raises whatever the collection raises -- callers treat a raising
    read-back as verifying nothing.
    """
    try:
        present = list(coll)
    except Exception:
        present = None
    if present:
        return present
    for attr in ("items", "added"):
        backing = getattr(coll, attr, None)
        if backing:
            return list(backing)
    if present is not None:
        return present
    # Indexable-only sequence (Count + __getitem__).
    n = getattr(coll, "Count", None)
    if n is None:
        n = len(coll)
    return [coll[i] for i in range(n)]


def collection_contains(coll, item, item_guid=""):
    """``(confirmed, error)``: is `item` in `coll` now?

    Matches by identity, or by GUID when both sides have one. A
    read-back that itself raises verifies nothing: ``(False, detail)``.
    """
    guid = (item_guid or guid_of(item) or "").lower()
    try:
        present = _members(coll)
    except Exception as exc:  # noqa: BLE001 -- reported via caller
        return False, f"read-back raised {type(exc).__name__}: {exc}"
    for member in present:
        if member is item:
            return True, None
        if guid and guid_of(member) == guid:
            return True, None
    return False, None


def verified_add(coll, item, *, item_guid="", label="collection",
                 catch=(AttributeError, TypeError), skip_if_present=False,
                 log=None):
    """``coll.Add(item)`` with read-back. Returns ``(ok, detail)``.

    `detail` is ``""`` on a clean landing, a note when the Add raised
    but the member is present, and a failure description (ready to
    prefix with ``WRITE_FAILED:``) when the member is absent on
    read-back. Exceptions outside `catch` propagate, preserving each
    call site's original failure posture. With `skip_if_present`, an
    already-present member is success without re-Adding (idempotent
    reference-collection semantics); sequence sites where duplicates
    are legitimate leave it off.
    """
    if skip_if_present:
        confirmed, _ = collection_contains(coll, item, item_guid)
        if confirmed:
            return True, ""
    write_error = None
    try:
        coll.Add(item)
    except catch as exc:
        write_error = f"{type(exc).__name__}: {exc}"
    confirmed, readback_error = collection_contains(coll, item, item_guid)
    if confirmed:
        if write_error is not None:
            (log or _log).warning(
                "%s.Add raised but read-back shows member present (%s)",
                label, write_error)
            return True, f"Add raised but member present: {write_error}"
        return True, ""
    detail = write_error or readback_error or (
        f"{label}.Add returned normally but member absent on read-back")
    return False, detail


def verified_insert(coll, index, item, *, item_guid="", label="collection",
                    catch=(AttributeError, TypeError), log=None):
    """``coll.Insert(index, item)`` with position read-back.

    Success requires the member at `index` afterwards (identity or
    GUID) -- sequence order is the point of an Insert. Returns
    ``(ok, detail)`` like :func:`verified_add`.
    """
    write_error = None
    try:
        coll.Insert(index, item)
    except catch as exc:
        write_error = f"{type(exc).__name__}: {exc}"
    guid = (item_guid or guid_of(item) or "").lower()
    try:
        present = _members(coll)
    except Exception as exc:  # noqa: BLE001 -- reported via caller
        present = []
        readback_error = f"read-back raised {type(exc).__name__}: {exc}"
    else:
        readback_error = None
    confirmed = (
        0 <= index < len(present)
        and (present[index] is item
             or (bool(guid) and guid_of(present[index]) == guid))
    )
    if confirmed:
        if write_error is not None:
            (log or _log).warning(
                "%s.Insert raised but read-back shows member at %d (%s)",
                label, index, write_error)
            return True, f"Insert raised but member present: {write_error}"
        return True, ""
    detail = write_error or readback_error or (
        f"{label}.Insert returned normally but member absent at "
        f"index {index} on read-back")
    return False, detail


def verified_write(write, readback, *, label="write",
                   catch=(AttributeError, TypeError), log=None):
    """Generic verified write for non-collection seams (multistring...).

    `write()` performs it; `readback()` returns True iff the value is
    present afterwards (it may raise -- treated as not confirmed).
    Returns ``(ok, detail)`` like :func:`verified_add`.
    """
    write_error = None
    try:
        write()
    except catch as exc:
        write_error = f"{type(exc).__name__}: {exc}"
    readback_error = None
    try:
        confirmed = bool(readback())
    except Exception as exc:  # noqa: BLE001 -- reported via caller
        confirmed = False
        readback_error = f"read-back raised {type(exc).__name__}: {exc}"
    if confirmed:
        if write_error is not None:
            (log or _log).warning(
                "%s raised but read-back shows value present (%s)",
                label, write_error)
            return True, f"write raised but value present: {write_error}"
        return True, ""
    detail = write_error or readback_error or (
        f"{label} returned normally but value absent on read-back")
    return False, detail


# ---------------------------------------------------------------------------
# Scalar writes (R6 extension, issues #878-#884 family): the automation
# moved from collection Add to scalar seams -- multistring ``set_String``,
# ``IStTxtPara.Contents`` assignment, RA/OA/bool/enum property sets -- where
# a setter returning normally but storing nothing was likewise counted as
# landed. Same contract: success only when read-back confirms.
# ---------------------------------------------------------------------------

def _text_of(value):
    """Plain text of a str / ITsString / duck fake, else None."""
    if value is None:
        return None
    if isinstance(value, str):
        return value
    for attr in ("Text", "text"):
        got = getattr(value, attr, None)
        if isinstance(got, str):
            return got
    return None


def _scalar_matches(want, got) -> bool:
    """Does read-back `got` confirm scalar write of `want`?

    Identity, None-ness, GUID (LCM wrappers differ per accessor call),
    ITsString text, then equality. Bool/int are not conflated
    (``True == 1`` would confirm a wrong-typed store).
    """
    if want is got:
        return True
    if want is None or got is None:
        return want is None and got is None
    want_guid, got_guid = guid_of(want), guid_of(got)
    if want_guid and got_guid:
        return want_guid == got_guid
    want_text, got_text = _text_of(want), _text_of(got)
    if want_text is not None and got_text is not None:
        return want_text == got_text
    if isinstance(want, bool) != isinstance(got, bool):
        return False
    try:
        return bool(want == got)
    except Exception:  # noqa: BLE001 -- uncomparable confirms nothing
        return False


def verified_setattr(obj, name, value, *, label=None,
                     catch=(AttributeError, TypeError), log=None):
    """``setattr(obj, name, value)`` with read-back. ``(ok, detail)``.

    For RA/OA/Contents/bool/enum/str property sets. Read-back compares
    via :func:`_scalar_matches` (identity/GUID/text/equality).
    """
    label = label or name
    write_error = None
    try:
        setattr(obj, name, value)
    except catch as exc:
        write_error = f"{type(exc).__name__}: {exc}"
    readback_error = None
    try:
        got = getattr(obj, name)
    except Exception as exc:  # noqa: BLE001 -- verifies nothing
        got = None
        readback_error = f"read-back raised {type(exc).__name__}: {exc}"
    else:
        if _scalar_matches(value, got):
            if write_error is not None:
                (log or _log).warning(
                    "%s set raised but read-back shows value present (%s)",
                    label, write_error)
                return True, f"set raised but value present: {write_error}"
            return True, ""
    detail = write_error or readback_error or (
        f"{label} set returned normally but value absent or differs "
        f"on read-back (got {got!r}, wanted {value!r})")
    return False, detail


def verified_setattr_or_raise(obj, name, value, *, label=None,
                              catch=(Exception,), log=None):
    """verified_setattr, raising ``RuntimeError(WRITE_FAILED: ...)``.

    For sites whose existing failure posture is an enclosing
    try/except drop/skip sink: the raise routes there exactly as a
    setter exception would, instead of passing silently.
    """
    ok, detail = verified_setattr(obj, name, value, label=label,
                                  catch=catch, log=log)
    if not ok:
        raise RuntimeError(f"WRITE_FAILED: {detail}")
    return True


def _multistring_text(ms, ws):
    """Current text at `ws` via get_String, else a duck fake's calls log."""
    getter = getattr(ms, "get_String", None)
    if callable(getter):
        got = _text_of(getter(ws))
        if got is not None:
            return got
    calls = getattr(ms, "calls", None)
    if calls:
        for ws_arg, val_arg in reversed(list(calls)):
            if ws_arg == ws:
                return _text_of(val_arg)
    return None


def verified_set_string(ms, ws, value, *, text=None, label="multistring",
                        catch=(AttributeError, TypeError), log=None):
    """``ms.set_String(ws, value)`` with read-back. ``(ok, detail)``.

    Expected text is `text` when given (value may be an ITsString
    built from it), else the text of `value` itself.
    """
    want = text if text is not None else _text_of(value)
    write_error = None
    try:
        ms.set_String(ws, value)
    except catch as exc:
        write_error = f"{type(exc).__name__}: {exc}"
    readback_error = None
    try:
        got = _multistring_text(ms, ws)
    except Exception as exc:  # noqa: BLE001 -- verifies nothing
        got = None
        readback_error = f"read-back raised {type(exc).__name__}: {exc}"
    if want is not None and got == want:
        if write_error is not None:
            (log or _log).warning(
                "%s.set_String raised but read-back shows text present (%s)",
                label, write_error)
            return True, f"set_String raised but text present: {write_error}"
        return True, ""
    detail = write_error or readback_error or (
        f"{label}.set_String returned normally but text absent or "
        f"differs on read-back (got {got!r}, wanted {want!r})")
    return False, detail


def verified_set_string_or_raise(ms, ws, value, *, text=None,
                                 label="multistring", catch=(Exception,),
                                 log=None):
    """verified_set_string, raising ``RuntimeError(WRITE_FAILED: ...)``."""
    ok, detail = verified_set_string(ms, ws, value, text=text, label=label,
                                     catch=catch, log=log)
    if not ok:
        raise RuntimeError(f"WRITE_FAILED: {detail}")
    return True
