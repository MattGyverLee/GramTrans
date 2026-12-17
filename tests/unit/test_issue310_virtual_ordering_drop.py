"""Issue #310: VirtualOrdering loss must be reported, not silent."""
from types import SimpleNamespace

from gramtrans.Lib import virtual_ordering


def test_report_emits_drop_per_virtual_ordering(monkeypatch):
    entry_guid = "eeeeeeee-0000-0000-0000-eeeeeeee0001"
    entry = SimpleNamespace(Guid=entry_guid, guid=entry_guid, Name="lion")
    vo_guid = "aaaaaaaa-0000-0000-0000-aaaaaaaa0001"
    ordering = SimpleNamespace(
        Guid=vo_guid,
        guid=vo_guid,
        SourceRA=entry,
        Field="Subentries",
    )
    index = {entry_guid.lower(): [ordering]}

    def _fake_index(_ctx):
        return index

    monkeypatch.setattr(virtual_ordering, "_virtual_order_index", _fake_index)
    dropped: list = []
    virtual_ordering.report_dropped_virtual_orderings(
        "LexEntry", entry, SimpleNamespace(), dropped)

    assert len(dropped) == 1
    assert dropped[0].owner_kind == "LexEntry"
    assert dropped[0].owner_guid == entry_guid
    assert dropped[0].field_name == "Subentries"
    assert "#310" in dropped[0].reason


def test_report_dedupes_same_ordering(monkeypatch):
    entry_guid = "bbbbbbbb-0000-0000-0000-bbbbbbbb0001"
    entry = SimpleNamespace(Guid=entry_guid, guid=entry_guid)
    vo = SimpleNamespace(
        Guid="cccccccc-0000-0000-0000-cccccccc0001",
        SourceRA=entry,
        Field="VisibleComplexFormBackRefs",
    )
    index = {entry_guid.lower(): [vo, vo]}

    monkeypatch.setattr(
        virtual_ordering, "_virtual_order_index", lambda _ctx: index)
    dropped: list = []
    virtual_ordering.report_dropped_virtual_orderings(
        "LexEntry", entry, object(), dropped)
    virtual_ordering.report_dropped_virtual_orderings(
        "LexEntry", entry, object(), dropped)
    assert len(dropped) == 1


def test_build_index_groups_by_source_guid():
    owner = SimpleNamespace(Guid="d1", guid="d1")
    other = SimpleNamespace(Guid="d2", guid="d2")
    vo1 = SimpleNamespace(SourceRA=owner, Field="Subentries")
    vo2 = SimpleNamespace(Source=other, Field="SensesOS")
    idx = {}
    for vo in (vo1, vo2):
        src = virtual_ordering._source_ref(vo)
        key = virtual_ordering._references._guid_str(src).lower()
        idx.setdefault(key, []).append(vo)
    assert len(idx["d1"]) == 1
    assert len(idx["d2"]) == 1