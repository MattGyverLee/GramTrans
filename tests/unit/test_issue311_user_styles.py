"""Issue #311 phase 1: explicit drops for user-created styles not on target."""

from types import SimpleNamespace

from gramtrans.Lib.models import DroppedItemRecord
from gramtrans.Lib.styles import (
    report_missing_named_styles_in_tss,
    report_missing_user_styles,
)


class _FakeStyle:
    def __init__(self, name, guid="aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"):
        self.Name = name
        self.Guid = guid


class _FakeLangProject:
    def __init__(self, styles):
        self.StylesOC = styles
        self.Guid = "11111111-2222-3333-4444-555555555555"
        self.Name = "Ejagham Mini"


class _FakeCache:
    def __init__(self, styles):
        self.LangProject = _FakeLangProject(styles)


class _FakeProject:
    def __init__(self, style_names):
        self.Cache = _FakeCache([_FakeStyle(n) for n in style_names])


def test_user_style_missing_on_target_emits_drop():
    source = _FakeProject(["Normal", "MyCustomGloss"])
    target = _FakeProject(["Normal", "Headword"])
    dropped: list[DroppedItemRecord] = []
    report_missing_user_styles(source, target, dropped)
    assert len(dropped) == 1
    assert dropped[0].item_name == "MyCustomGloss"
    assert dropped[0].field_name == "StylesOC"
    assert "#311" in dropped[0].reason


def test_preview_and_move_share_baseline_cache():
    source = _FakeProject(["OnlyOnSource"])
    target = _FakeProject(["Stock"])
    ctx = SimpleNamespace()
    dropped: list[DroppedItemRecord] = []
    report_missing_user_styles(source, target, dropped, context=ctx)
    assert len(dropped) == 1
    assert hasattr(ctx, "_styles_target_baseline_names")
    assert "Stock" in ctx._styles_target_baseline_names


class _FakeTss:
    RunCount = 1

    def get_Properties(self, _i):
        return self

    def GetStrPropValue(self, _prop):
        return "MissingStyle"


def test_named_style_in_tss_absent_on_target():
    target = _FakeProject(["Normal"])
    dropped: list[DroppedItemRecord] = []
    report_missing_named_styles_in_tss(
        _FakeTss(),
        target,
        owner_kind="LexEntryRef",
        owner_guid="ref-guid",
        owner_label="Complex Form",
        field_name="Summary",
        dropped=dropped,
    )
    assert len(dropped) == 1
    assert dropped[0].item_name == "MissingStyle"
    assert "absent on target" in dropped[0].reason


def test_named_style_present_on_target_is_silent():
    target = _FakeProject(["Normal", "MissingStyle"])
    dropped: list[DroppedItemRecord] = []
    report_missing_named_styles_in_tss(
        _FakeTss(),
        target,
        owner_kind="LexEntryRef",
        owner_guid="ref-guid",
        owner_label="Complex Form",
        field_name="Summary",
        dropped=dropped,
    )
    assert dropped == []