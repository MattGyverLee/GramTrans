"""Issue #873: ReversalForm alt write must read-back after silent no-op."""

from __future__ import annotations

from types import SimpleNamespace

from gramtrans.Lib import reversals
from gramtrans.Lib.models import DroppedItemRecord, GrammarCategory, SkipReason


class _SilentSetString:
    def set_string(self, _ws_id, _text):
        return None

    def get_string(self, _ws_id):
        return None


class _StoringSetString:
    def __init__(self) -> None:
        self._data: dict[str, str] = {}

    def set_string(self, ws_id, text) -> None:
        self._data[ws_id] = text

    def get_string(self, ws_id):
        return self._data.get(ws_id)


def test_silent_set_string_no_op_reports_write_failed_drop():
    entry = SimpleNamespace(ReversalForm=_SilentSetString())
    dropped: list = []
    reversals._set_reversal_form_alt(
        entry, SimpleNamespace(), "en", "lemma", dropped=dropped, entry_guid="e-873")
    assert len(dropped) == 1
    rec = dropped[0]
    assert isinstance(rec, DroppedItemRecord)
    assert rec.field_name == "ReversalForm"
    assert "WRITE_FAILED" in rec.reason
    assert "read-back" in rec.reason


def test_silent_set_string_no_op_sinks_to_exec_skips():
    entry = SimpleNamespace(ReversalForm=_SilentSetString())
    exec_skips = []
    ctx = type("Ctx", (), {"_exec_skips": exec_skips})()
    reversals._set_reversal_form_alt(
        entry, SimpleNamespace(), "fr", "mot",
        dropped=[], entry_guid="e-873b", ctx=ctx)
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.ENTRY
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "WRITE_FAILED" in sk.detail
    assert "read-back" in sk.detail


def test_storing_set_string_still_succeeds_with_read_back():
    ms = _StoringSetString()
    entry = SimpleNamespace(ReversalForm=ms)
    dropped: list = []
    reversals._set_reversal_form_alt(
        entry, SimpleNamespace(), "en", "run", dropped=dropped, entry_guid="e-ok")
    assert dropped == []
    assert ms.get_string("en") == "run"