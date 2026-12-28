"""Issue #867: enrichment _create_collection_child read-backs owning Add."""
from __future__ import annotations

from types import SimpleNamespace

from gramtrans.Lib import transfer
from gramtrans.Lib.models import OwnedCreateKind, OwnedObjectSpec


class _SilentAddCollection:
    """`.Add` no-op: simulates LCM/pythonnet silent collection failure."""

    def __init__(self):
        self._members = []

    def Add(self, _obj):
        return None

    def __iter__(self):
        return iter(self._members)


class _GuidChild:
    def __init__(self, guid: str):
        self.guid = guid.lower()
        self.Guid = self.guid


def test_create_collection_child_reports_silent_add_no_op(monkeypatch):
    spec = OwnedObjectSpec(
        owner_class="PartOfSpeech",
        owning_field="AffixSlotsOC",
        factory="IMoInflAffixSlotFactory",
        create_kind=OwnedCreateKind.UNOWNED_THEN_ADD,
    )
    child_guid = "slot-867-silent-add"
    src_child = _GuidChild(child_guid)
    live = _SilentAddCollection()
    new_child = _GuidChild(child_guid)

    monkeypatch.setattr(
        transfer,
        "_enrichment_factory_name",
        lambda _s: "IMoInflAffixSlotFactory",
    )
    monkeypatch.setattr(
        transfer,
        "_owned_mod",
        lambda: SimpleNamespace(
            _get_owned_factory=lambda _t, _f: object(),
        ),
    )
    monkeypatch.setattr(
        transfer,
        "_categories_mod",
        lambda: SimpleNamespace(
            _guid_str_from=lambda o: getattr(o, "guid", "") or "",
            create_with_guid=lambda *_a, **_k: new_child,
        ),
    )

    created, reason = transfer._create_collection_child(
        spec, src_child, receiver=object(), live=live, target=object(),
    )
    assert created is None
    assert reason
    assert "read-back" in reason.lower()