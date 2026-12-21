"""Issue #531 — plan-time partial SensesRS losses must reach exec_skips."""

from __future__ import annotations

from types import SimpleNamespace

from gramtrans.Lib import reversals
from gramtrans.Lib.models import DroppedItemRecord, GrammarCategory, SkipReason


class _WS:
    def __init__(self, tag, handle):
        self.Id = tag
        self.Handle = handle


class _FakeTs:
    def __init__(self, text):
        self.Text = text or None


class _FakeMultiString:
    def __init__(self, data):
        self._data = dict(data)

    def get_String(self, ws_handle):  # noqa: N802
        return _FakeTs(self._data.get(ws_handle))


class _Sense:
    def __init__(self, guid):
        self.Guid = self.guid = guid


class _Entry:
    def __init__(self, guid, senses, alts):
        self.Guid = self.guid = guid
        self.SensesRS = list(senses)
        self.ReversalForm = _FakeMultiString(alts)
        self.PartOfSpeechRA = None
        self.SubentriesOS = []


class _Index:
    def __init__(self, guid, ws, entries):
        self.Guid = self.guid = guid
        self.WritingSystem = ws
        self.EntriesOC = list(entries)
        self.PartsOfSpeechOA = None


class _WSRepo:
    def __init__(self, ws):
        self._ws = list(ws)

    def GetAll(self):  # noqa: N802
        return list(self._ws)


class _Indexes:
    def __init__(self, idx=()):
        self._idx = list(idx)

    def GetAll(self):  # noqa: N802
        return list(self._idx)


class _Project:
    def __init__(self, ws, indexes=()):
        self.WritingSystems = _WSRepo(ws)
        self.ReversalIndexes = _Indexes(indexes)


def _exec_skips_ctx():
    exec_skips = []
    return SimpleNamespace(_exec_skips=exec_skips), exec_skips


def test_plan_reversals_partial_sense_member_reports_exec_skip():
    entry = _Entry("e1", [_Sense("s1"), _Sense("s2")], {1: "run"})
    src = _Project([_WS("en", 1)], indexes=[_Index("idx", "en", [entry])])
    target = _Project([_WS("en", 10)])
    ctx, exec_skips = _exec_skips_ctx()

    decisions = reversals.plan_reversals({"s1"}, src, target, ctx, {}, None)

    assert len(decisions) == 1
    assert decisions[0].linked_sense_guids == ("s1",)
    assert len(decisions[0].dropped_sense_members) == 1
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category == GrammarCategory.ENTRY
    assert sk.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "SensesRS" in sk.detail
    assert "member not in copy set" in sk.detail


def test_plan_reversals_partial_sense_still_appends_dropped_collector():
    entry = _Entry("e1", [_Sense("s1"), _Sense("s2")], {1: "run"})
    src = _Project([_WS("en", 1)], indexes=[_Index("idx", "en", [entry])])
    target = _Project([_WS("en", 10)])
    dropped: list = []
    ctx = SimpleNamespace(_ws_map={})

    decisions = reversals.plan_reversals({"s1"}, src, target, ctx, {}, dropped)

    assert len(decisions) == 1
    assert len(dropped) == 1
    assert isinstance(dropped[0], DroppedItemRecord)
    assert dropped[0].field_name == "SensesRS"
    assert dropped[0].reason == "member not in copy set"