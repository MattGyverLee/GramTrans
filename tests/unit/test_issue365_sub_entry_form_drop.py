"""Issue #365: sub-entry primary ReversalForm write must use the run dropped collector."""

import sys
from types import ModuleType, SimpleNamespace

from gramtrans.Lib import reversals


def _install_fake_ts_string_utils():
    mod = ModuleType("SIL.LCModel.Core.Text")

    class _TsStringUtils:
        @staticmethod
        def MakeString(text, _handle):
            return text

    mod.TsStringUtils = _TsStringUtils
    sys.modules["SIL.LCModel.Core.Text"] = mod


class _Parent:
    def __init__(self):
        self.SubentriesOS = _AddList()


class _AddList(list):
    def Add(self, item):
        self.append(item)


class _DotNetForm:
    def set_String(self, _handle, _value):  # noqa: N802
        raise AssertionError("must not be called when WS handle is absent")


class _SubEntry:
    def __init__(self):
        self.ReversalForm = _DotNetForm()


class _Target:
    def WSHandle(self, ws_id):  # noqa: N802
        return None


class _Factory:
    def Create(self, guid=None):  # noqa: N802
        return _SubEntry()


def test_create_sub_entry_primary_form_failure_emits_drop(monkeypatch):
    monkeypatch.setattr(
        reversals.owned,
        "_get_owned_factory",
        lambda _target, _name: _Factory(),
    )
    monkeypatch.setattr(
        reversals.owned,
        "_create_owned_via_factory",
        lambda factory, guid, _class_name: factory.Create(guid=guid),
    )
    monkeypatch.setattr(reversals._texts, "_is_dotnet_object", lambda _ms: True)
    _install_fake_ts_string_utils()

    decision = SimpleNamespace(source_entry_guid="rev-sub-guid-9")
    dropped: list = []
    entry = reversals._create_sub_entry(
        target=_Target(),
        parent_entry=_Parent(),
        primary_ws_id="zz-absent",
        primary_text="dog",
        first_sense=None,
        decision=decision,
        dropped=dropped,
    )

    assert entry is not None
    assert len(dropped) == 1
    rec = dropped[0]
    assert rec.field_name == "ReversalForm"
    assert rec.owner_guid == "rev-sub-guid-9"
    assert rec.item_name == "zz-absent"
    assert "writing system 'zz-absent' absent in target" in rec.reason


def test_create_sub_entry_primary_form_failure_silent_without_fix(monkeypatch):
    """Regression guard: omitting `dropped` on the call used to lose the report."""
    recorded = []

    def _spy(entry, target, ws_id, text, dropped=None, entry_guid="", ctx=None):
        recorded.append(dropped)

    monkeypatch.setattr(reversals, "_set_reversal_form_alt", _spy)
    monkeypatch.setattr(
        reversals.owned,
        "_get_owned_factory",
        lambda _target, _name: _Factory(),
    )
    monkeypatch.setattr(
        reversals.owned,
        "_create_owned_via_factory",
        lambda factory, guid, _class_name: factory.Create(guid=guid),
    )

    run_dropped: list = []
    decision = SimpleNamespace(source_entry_guid="rev-sub-guid-2")
    reversals._create_sub_entry(
        target=object(),
        parent_entry=_Parent(),
        primary_ws_id="en",
        primary_text="cat",
        first_sense=None,
        decision=decision,
        dropped=run_dropped,
    )
    assert recorded == [run_dropped]