"""Unit tests for gramtrans.Lib.verified_write (ratchet R6 seam)."""

from __future__ import annotations

from gramtrans.Lib.verified_write import (
    collection_contains,
    verified_add,
    verified_insert,
    verified_write,
)


class _Item:
    def __init__(self, guid):
        self.guid = guid


class _Coll:
    """LCM-collection double; `mode` picks the failure shape."""

    def __init__(self, mode="ok", members=()):
        self.mode = mode
        self.members = list(members)

    def __iter__(self):
        if self.mode == "unreadable":
            raise TypeError("cannot iterate")
        return iter(self.members)

    def Add(self, item):
        if self.mode == "noop":
            return
        self.members.append(item)
        if self.mode == "raise_after_land":
            raise TypeError("landed then raised")
        if self.mode == "raise_no_land":
            self.members.pop()
            raise TypeError("refused")

    def Insert(self, index, item):
        if self.mode == "noop":
            return
        self.members.insert(index, item)


def test_add_lands_clean():
    coll, item = _Coll(), _Item("g1")
    ok, detail = verified_add(coll, item)
    assert ok and detail == "" and coll.members == [item]


def test_add_silent_noop_is_failure():
    ok, detail = verified_add(_Coll("noop"), _Item("g1"), label="TargetsRS")
    assert not ok and "absent on read-back" in detail


def test_add_raises_but_landed_is_success():
    ok, detail = verified_add(_Coll("raise_after_land"), _Item("g1"))
    assert ok and "present" in detail


def test_add_raises_and_absent_is_failure_with_error():
    ok, detail = verified_add(_Coll("raise_no_land"), _Item("g1"))
    assert not ok and "TypeError: refused" in detail


def test_add_unreadable_collection_verifies_nothing():
    ok, detail = verified_add(_Coll("unreadable"), _Item("g1"))
    assert not ok and "read-back raised" in detail


def test_add_matches_by_guid_across_wrappers():
    # Member present under a different wrapper instance, same GUID:
    # Add no-ops (already there) and read-back confirms by GUID.
    coll = _Coll("noop", members=[_Item("G1")])
    ok, _ = verified_add(coll, _Item("g1"))
    assert ok


def test_add_skip_if_present_does_not_readd():
    item = _Item("g1")
    coll = _Coll(members=[item])
    ok, _ = verified_add(coll, item, skip_if_present=True)
    assert ok and coll.members == [item]
    # Without the flag the duplicate Add really happens (sequences).
    ok, _ = verified_add(coll, item)
    assert ok and coll.members == [item, item]


def test_add_uncaught_exception_type_propagates():
    class Boom(_Coll):
        def Add(self, item):
            raise RuntimeError("boom")

    try:
        verified_add(Boom(), _Item("g1"))
    except RuntimeError:
        pass
    else:  # pragma: no cover
        raise AssertionError("RuntimeError should propagate")
    ok, detail = verified_add(Boom(), _Item("g1"), catch=Exception)
    assert not ok and "RuntimeError: boom" in detail


def test_insert_position_readback():
    a, b, c = _Item("a"), _Item("b"), _Item("c")
    coll = _Coll(members=[a, c])
    ok, _ = verified_insert(coll, 1, b)
    assert ok and coll.members == [a, b, c]
    ok, detail = verified_insert(_Coll("noop", members=[a, c]), 1, b)
    assert not ok and "index 1" in detail


def test_collection_contains_identity_without_guid():
    item = object()
    assert collection_contains(_Coll(members=[item]), item) == (True, None)
    assert collection_contains(_Coll(), item) == (False, None)


def test_verified_write_generic():
    state = {}
    ok, _ = verified_write(lambda: state.update(v="x"),
                           lambda: state.get("v") == "x")
    assert ok
    ok, detail = verified_write(lambda: None, lambda: False,
                                label="ReversalForm alt")
    assert not ok and "absent on read-back" in detail

    def bad_readback():
        raise TypeError("nope")

    ok, detail = verified_write(lambda: None, bad_readback)
    assert not ok and "read-back raised" in detail
