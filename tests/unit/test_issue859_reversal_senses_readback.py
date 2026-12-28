"""Issue #859: SensesRS silent Add no-op must emit WRITE_FAILED after read-back."""

from types import SimpleNamespace

from gramtrans.Lib import reversals


class _SilentNoopColl(list):
    """Add returns normally but does not retain the member (LCM no-op class)."""

    def Add(self, item):
        pass

    def __contains__(self, item):
        return False


def test_senses_rs_silent_add_noop_is_reported():
    sense = SimpleNamespace(Guid="s1", guid="s1")
    entry = SimpleNamespace(Guid="e1", SensesRS=_SilentNoopColl())
    dropped: list = []
    reversals._link_remaining_senses(
        entry, [sense], dropped=dropped,
        owner_guid="src-entry-guid", owner_label="lemma",
    )
    assert len(dropped) == 1
    assert dropped[0].field_name == "SensesRS"
    assert dropped[0].item_guid == "s1"
    assert "WRITE_FAILED" in dropped[0].reason
    assert "absent on read-back" in dropped[0].reason


def test_senses_rs_add_raises_still_reports_write_failed():
    sense = SimpleNamespace(Guid="s1", guid="s1")

    def _boom(_item):
        raise TypeError("collection read-only")

    entry = SimpleNamespace(
        SensesRS=SimpleNamespace(Add=_boom, __contains__=lambda *_a: False),
    )
    dropped: list = []
    reversals._link_remaining_senses(entry, [sense], dropped=dropped, owner_guid="e")
    assert len(dropped) == 1
    assert "WRITE_FAILED" in dropped[0].reason
    assert "TypeError" in dropped[0].reason