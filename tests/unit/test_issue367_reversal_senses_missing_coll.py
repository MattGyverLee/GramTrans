"""Issue #367: missing SensesRS on reversal entries must emit drop records."""

from types import SimpleNamespace

from gramtrans.Lib import reversals


def test_missing_senses_rs_reports_each_pending_sense():
    sense_a = SimpleNamespace(Guid="a", guid="a")
    sense_b = SimpleNamespace(Guid="b", guid="b")
    entry = SimpleNamespace(Guid="entry-guid")
    dropped: list = []
    reversals._link_remaining_senses(
        entry, [sense_a, sense_b], dropped=dropped,
        owner_guid="src-entry", owner_label="run",
    )
    assert len(dropped) == 2
    assert {d.item_guid for d in dropped} == {"a", "b"}
    assert all(d.field_name == "SensesRS" for d in dropped)
    assert all("unavailable on entry" in d.reason for d in dropped)
    assert all(d.owner_guid == "src-entry" for d in dropped)


def test_missing_senses_rs_silent_without_drop_collector():
    sense = SimpleNamespace(Guid="s", guid="s")
    entry = SimpleNamespace()
    reversals._link_remaining_senses(entry, [sense])