"""Issue #865: UNOWNED_THEN_ADD owning_collection Add read-backs silent no-op."""

from __future__ import annotations

from types import SimpleNamespace

from gramtrans.Lib import owned
from gramtrans.Lib.verified_write import collection_contains
from gramtrans.Lib.models import OwnedCreateKind, OwnedObjectSpec


class _Child:
    def __init__(self, guid: str) -> None:
        self.Guid = guid
        self.guid = guid


class _NoOpAddColl:
    def __iter__(self):
        return iter([])

    def Add(self, _item) -> None:
        pass


class _FakePronFactory:
    def Create(self, _guid):
        return _Child("pron-guid-1")


def test_unowned_then_add_noop_raises_with_readback_detail(monkeypatch):
    spec = OwnedObjectSpec(
        owner_class="LexEntry",
        owning_field="PronunciationsOS",
        factory="ILexPronunciationFactory",
        create_kind=OwnedCreateKind.UNOWNED_THEN_ADD,
        child_refs=(),
        recurse=False,
    )
    new_owner = type("Entry", (), {"PronunciationsOS": _NoOpAddColl()})()
    src_child = _Child("pron-guid-1")
    monkeypatch.setattr(owned, "_get_owned_factory", lambda _t, _f: _FakePronFactory())

    try:
        owned._create_owned_child(
            spec,
            src_child,
            new_owner,
            ctx=SimpleNamespace(target_handle=object()),
            tag=None,
            resolver_cache={},
            dropped=[],
            guid="pron-guid-1",
        )
    except RuntimeError as exc:
        assert "read-back" in str(exc).lower()
    else:
        raise AssertionError("expected RuntimeError on silent Add no-op")


def test_collection_contains_identity_and_guid():
    child = _Child("g1")
    coll = [child]
    assert collection_contains(coll, child, "g1") == (True, None)
    assert collection_contains(coll, _Child("g1"), "g1") == (True, None)
    assert collection_contains(coll, _Child("g2"), "g2") == (False, None)