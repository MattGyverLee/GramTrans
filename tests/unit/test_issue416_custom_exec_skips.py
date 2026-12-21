"""Issue #416: custom-field drops must reach exec_skips without drop collector."""
from __future__ import annotations

from types import SimpleNamespace

from gramtrans.Lib import custom_values
from gramtrans.Lib.models import (
    DroppedItemRecord,
    GrammarCategory,
    SkipReason,
)

STRING, INT = 13, 2
_hvo = 0


class _Obj:
    def __init__(self, guid):
        global _hvo
        _hvo += 1
        self.Hvo = _hvo
        self.guid = guid
        self.ClassName = "LexSense"


class _Sda:
    def __init__(self):
        self.values = {}

    def get_StringProp(self, hvo, flid):
        from types import SimpleNamespace
        return SimpleNamespace(Text=self.values.get((hvo, flid), ""))

    def SetString(self, hvo, flid, tss):
        self.values[hvo, flid] = tss.Text


class _Project:
    def __init__(self, fields):
        self.fields = fields
        self.CustomFields = self
        self.sda = _Sda()
        self.Cache = SimpleNamespace(
            DomainDataByFlid=self.sda,
            MetaDataCacheAccessor=SimpleNamespace(
                GetFieldType=lambda flid: next(t for f, _, _, t in fields if f == flid)),
            WritingSystemFactory=SimpleNamespace(GetStrFromWs=lambda h: "en"),
            ServiceLocator=SimpleNamespace(
                ObjectRepository=SimpleNamespace(GetObject=lambda h: None)))

    def GetAllFields(self, cls):
        return [(f, n, t, "") for f, c, n, t in self.fields if c == cls]

    def FindField(self, cls, name):
        return next((f for f, c, n, _ in self.fields if (c, n) == (cls, name)), None)


def test_report_custom_field_drop_emits_drop_when_collector_wired():
    dropped: list = []
    rec = DroppedItemRecord(
        owner_kind="LexSense",
        owner_guid="aaaa-bbbb",
        owner_label="sense",
        field_name="custom field LexSense.Note",
        item_name="value",
        item_guid="",
        reason="unit test",
    )
    custom_values._report_custom_field_drop(dropped, rec)
    assert len(dropped) == 1
    assert dropped[0] is rec


def test_report_custom_field_drop_appends_skip_when_only_exec_skips_wired():
    exec_skips: list = []
    ctx = SimpleNamespace(
        _exec_skips=exec_skips,
        _closure_category=GrammarCategory.AFFIXES,
    )
    rec = DroppedItemRecord(
        owner_kind="LexSense",
        owner_guid="AAAA-BBBB-CCCC-DDDD",
        owner_label="sense",
        field_name="custom field LexSense.Note",
        item_name="value",
        item_guid="",
        reason="type mismatch",
    )
    custom_values._report_custom_field_drop(None, rec, ctx)
    assert len(exec_skips) == 1
    sk = exec_skips[0]
    assert sk.category is GrammarCategory.AFFIXES
    assert sk.source_guid == "aaaa-bbbb-cccc-dddd"
    assert sk.reason is SkipReason.DEPENDENCY_UNRESOLVED
    assert "custom field LexSense.Note" in sk.detail
    assert "type mismatch" in sk.detail


def test_value_filler_drop_closure_uses_exec_skips_without_dropped():
    """Integration: blocked field on a hand-built filler calls the sink."""
    src = _Obj("e")
    new = _Obj("e2")
    source = _Project([(1, "LexEntry", "F", STRING)])
    target = _Project([(2, "LexEntry", "F", INT)])
    source.sda.values[src.Hvo, 1] = "x"
    record = SimpleNamespace(
        owner_class="LexEntry",
        name="F",
        field_id=1,
        field_type=STRING,
        guid="cf:LexEntry:F",
    )
    filler = custom_values.ValueFiller(source, target, [record], {}, write=True)
    exec_skips: list = []
    ctx = SimpleNamespace(
        _exec_skips=exec_skips,
        _closure_category=GrammarCategory.STEMS,
    )
    filler.fill("LexEntry", src, new, None, owner_guid="owner", ctx=ctx)
    assert len(exec_skips) == 1
    assert exec_skips[0].category is GrammarCategory.STEMS
    assert ("different type" in exec_skips[0].detail
            or "does not exist" in exec_skips[0].detail)