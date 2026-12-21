"""Issue #363: duck-typed ReversalForm set_String failures must emit drops."""

from types import SimpleNamespace

from gramtrans.Lib import reversals


def test_lcm_shaped_set_string_type_error_is_reported():
    class _Ms:
        def set_String(self, _ws, _value):  # noqa: N802
            raise TypeError("read-only multistring")

    entry = SimpleNamespace(ReversalForm=_Ms())
    dropped: list = []
    reversals._set_reversal_form_alt(
        entry,
        SimpleNamespace(),
        "fr",
        "mot",
        dropped=dropped,
        entry_guid="entry-guid-1",
    )
    assert len(dropped) == 1
    assert dropped[0].field_name == "ReversalForm"
    assert dropped[0].owner_guid == "entry-guid-1"
    assert dropped[0].item_name == "fr"
    assert "ReversalForm write failed: TypeError" in dropped[0].reason


def test_lcm_shaped_success_emits_no_drop():
    class _Ms:
        def __init__(self):
            self.calls = []

        def set_String(self, ws, value):  # noqa: N802
            self.calls.append((ws, value))

    ms = _Ms()
    entry = SimpleNamespace(ReversalForm=ms)
    dropped: list = []
    reversals._set_reversal_form_alt(
        entry, SimpleNamespace(), "en", "lemma", dropped=dropped, entry_guid="e",
    )
    assert ms.calls == [("en", "lemma")]
    assert dropped == []