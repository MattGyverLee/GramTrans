"""Issue #361: SensesRS.Add failures in reversals must emit drop records."""

from types import SimpleNamespace

from gramtrans.Lib import reversals


def test_senses_rs_add_type_error_is_reported():
    sense = SimpleNamespace(Guid="s1", guid="s1")

    def _boom(_item):
        raise TypeError("collection read-only")

    entry = SimpleNamespace(
        Guid="e1",
        SensesRS=SimpleNamespace(Add=_boom, __contains__=lambda *_a: False),
    )
    dropped: list = []
    reversals._link_remaining_senses(
        entry, [sense], dropped=dropped,
        owner_guid="src-entry-guid", owner_label="lemma",
    )
    assert len(dropped) == 1
    assert dropped[0].field_name == "SensesRS"
    assert dropped[0].owner_guid == "src-entry-guid"
    assert dropped[0].item_guid == "s1"
    assert "WRITE_FAILED" in dropped[0].reason
    assert "TypeError" in dropped[0].reason


class _FakeSensesRSColl(list):
    """Iterable like LCM collections; supports read-back by GUID after Add."""

    def __contains__(self, item):
        return any(getattr(x, "guid", None) == getattr(item, "guid", None) for x in self)

    def Add(self, item):
        if getattr(item, "guid", None) == "b":
            raise AttributeError("no Add")
        self.append(item)


def test_senses_rs_add_reports_each_failed_member():
    sense_a = SimpleNamespace(Guid="a", guid="a")
    sense_b = SimpleNamespace(Guid="b", guid="b")
    coll = _FakeSensesRSColl()
    entry = SimpleNamespace(SensesRS=coll)
    dropped: list = []
    reversals._link_remaining_senses(
        entry, [sense_a, sense_b], dropped=dropped, owner_guid="e",
    )
    assert list(coll) == [sense_a]
    assert len(dropped) == 1
    assert dropped[0].item_guid == "b"