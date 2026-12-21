"""Issue #533 — plan-time PartOfSpeechRA list-absent losses must reach exec_skips."""

from __future__ import annotations

from types import SimpleNamespace

from gramtrans.Lib import reversals
from gramtrans.Lib.models import DroppedItemRecord, GrammarCategory, ReferenceAction, SkipReason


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


class _POS:
    def __init__(self, guid, name="Noun"):
        self.Guid = self.guid = guid
        self.Name = name


class _Sense:
    def __init__(self, guid):
        self.Guid = self.guid = guid


class _Entry:
    def __init__(self, guid, senses, alts, pos=None):
        self.Guid = self.guid = guid
        self.SensesRS = list(senses)
        self.ReversalForm = _FakeMultiString(alts)
        self.PartOfSpeechRA = pos
        self.SubentriesOS = []


class _Index:
    def __init__(self, guid, ws, entries, parts_of_speech_oa=object()):
        self.Guid = self.guid = guid
        self.WritingSystem = ws
        self.EntriesOC = list(entries)
        self.PartsOfSpeechOA = parts_of_speech_oa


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


def test_plan_reversals_pos_list_absent_reports_exec_skip():
    pos = _POS("pos1")
    entry = _Entry("e1", [_Sense("s1")], {1: "run"}, pos=pos)
    # Target index exists but has no category list (PartsOfSpeechOA=None).
    src = _Project(
        [_WS("en", 1)],
        indexes=[_Index("idx", "en", [entry], parts_of_speech_oa=None)],
    )
    target = _Project([_WS("en", 10)])
    ctx, exec_skips = _exec_skips_ctx()

    decisions = reversals.plan_reversals({"s1"}, src, target, ctx, {}, None)

    assert len(decisions) == 1
    assert decisions[0].pos_decision is not None
    assert decisions[0].pos_decision.action == ReferenceAction.REPORT_DROPPED
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category == GrammarCategory.ENTRY
    assert sk.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "PartOfSpeechRA" in sk.detail
    assert "target reversal category list absent" in sk.detail


def test_plan_reversals_pos_list_absent_still_appends_dropped_collector():
    pos = _POS("pos1")
    entry = _Entry("e1", [_Sense("s1")], {1: "run"}, pos=pos)
    src = _Project(
        [_WS("en", 1)],
        indexes=[_Index("idx", "en", [entry], parts_of_speech_oa=None)],
    )
    target = _Project([_WS("en", 10)])
    dropped: list = []
    ctx = SimpleNamespace(_ws_map={})

    decisions = reversals.plan_reversals({"s1"}, src, target, ctx, {}, dropped)

    assert len(decisions) == 1
    assert len(dropped) == 1
    assert isinstance(dropped[0], DroppedItemRecord)
    assert dropped[0].field_name == "PartOfSpeechRA"
    assert dropped[0].reason == "target reversal category list absent"