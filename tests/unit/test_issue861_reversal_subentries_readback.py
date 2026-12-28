"""Issue #861: SubentriesOS silent Add no-op must emit WRITE_FAILED after read-back."""

from types import SimpleNamespace
from gramtrans.Lib import reversals
from gramtrans.Lib.models import ReversalDecision


class _SilentNoopColl:
    """Add returns normally but does not retain the member (LCM no-op class)."""

    def Add(self, item):
        pass

    def __iter__(self):
        return iter(())


def _entry_decision(*, guid="sub1", ws="en", text="sub-lemma"):
    return ReversalDecision(
        source_entry_guid=guid,
        target_index_ref=object(),
        target_ws_id=ws,
        pos_decision=None,
        reversal_form_alts={ws: text},
    )


def test_sub_entry_subentries_os_silent_add_noop_is_reported(monkeypatch):
    new_sub = SimpleNamespace(Guid="sub1", guid="sub1")
    parent = SimpleNamespace(SubentriesOS=_SilentNoopColl())

    monkeypatch.setattr(
        reversals.owned, "_get_owned_factory", lambda *_a: object())
    monkeypatch.setattr(
        reversals.owned, "_create_owned_via_factory",
        lambda *_a, **_k: new_sub)
    monkeypatch.setattr(
        reversals, "_set_reversal_form_alt", lambda *_a, **_k: None)

    dropped: list = []
    result = reversals._create_sub_entry(
        object(), parent, "en", "sub-lemma", None,
        _entry_decision(), dropped, None)
    assert result is None
    assert len(dropped) == 1
    assert dropped[0].field_name == "SubentriesOS"
    assert dropped[0].item_guid == "sub1"
    assert "WRITE_FAILED" in dropped[0].reason
    assert "absent on read-back" in dropped[0].reason


def test_sub_entry_subentries_os_add_raises_still_reports_write_failed(monkeypatch):
    new_sub = SimpleNamespace(Guid="sub1", guid="sub1")

    class _Subentries:
        def __iter__(self):
            return iter(())

        def Add(self, _entry):
            raise TypeError("collection read-only")

    parent = SimpleNamespace(SubentriesOS=_Subentries())

    monkeypatch.setattr(
        reversals.owned, "_get_owned_factory", lambda *_a: object())
    monkeypatch.setattr(
        reversals.owned, "_create_owned_via_factory",
        lambda *_a, **_k: new_sub)

    dropped: list = []
    result = reversals._create_sub_entry(
        object(), parent, "en", "sub-lemma", None,
        _entry_decision(), dropped, None)
    assert result is None
    assert len(dropped) == 1
    assert "WRITE_FAILED" in dropped[0].reason
    assert "TypeError" in dropped[0].reason


def test_sub_entry_create_failure_still_reports_create_failed(monkeypatch):
    class _Parent:
        SubentriesOS = _SilentNoopColl()

    monkeypatch.setattr(
        reversals.owned, "_get_owned_factory",
        lambda *_a: (_ for _ in ()).throw(RuntimeError("factory missing")))

    dropped: list = []
    reversals._create_sub_entry(
        object(), _Parent(), "en", "sub-lemma", None,
        _entry_decision(guid="sub-create-fail"), dropped, None)
    assert len(dropped) == 1
    assert "create failed" in dropped[0].reason
    assert "factory missing" in dropped[0].reason


def test_sub_entry_subentries_os_silent_add_noop_reports_exec_skip(monkeypatch):
    new_sub = SimpleNamespace(Guid="sub1", guid="sub1")
    parent = SimpleNamespace(SubentriesOS=_SilentNoopColl())

    monkeypatch.setattr(
        reversals.owned, "_get_owned_factory", lambda *_a: object())
    monkeypatch.setattr(
        reversals.owned, "_create_owned_via_factory",
        lambda *_a, **_k: new_sub)

    class _Ctx:
        def __init__(self):
            self._exec_skips = []

    ctx = _Ctx()
    result = reversals._create_sub_entry(
        object(), parent, "en", "sub-lemma", None,
        _entry_decision(), None, ctx)
    assert result is None
    assert len(ctx._exec_skips) == 1
    assert "WRITE_FAILED" in ctx._exec_skips[0].detail