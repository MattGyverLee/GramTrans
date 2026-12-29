"""Issue #311 phase 2: user-created StStyle transfer + name-keyed comparator.

Phase 1 reported missing user styles; phase 2 creates them on the target
(matched by name, stock linked not duplicated, divergent same-name
definitions per conflict mode) and promotes StStyle in the census.
"""

from types import SimpleNamespace

from gramtrans.Lib.models import ConflictMode, DroppedItemRecord
from gramtrans.Lib.styles import (
    compare_styles_by_name,
    plan_user_styles,
    report_missing_named_styles_in_tss,
    transfer_user_styles,
)


class _FakeStyle:
    def __init__(self, name, guid="aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
                 built_in=None, **fields):
        self.Name = name
        self.Guid = guid
        if built_in is not None:
            self.IsBuiltIn = built_in
        self.ShortName = fields.pop("ShortName", name)
        self.Type = fields.pop("Type", 0)
        self.Context = fields.pop("Context", 0)
        self.Structure = fields.pop("Structure", 0)
        self.Function = fields.pop("Function", 0)
        self.UserLevel = fields.pop("UserLevel", 0)
        self.IsPublishedTextStyle = fields.pop("IsPublishedTextStyle", True)
        self.IsFootnoteStyle = fields.pop("IsFootnoteStyle", False)
        self.BasedOnRA = fields.pop("BasedOnRA", None)
        self.NextRA = fields.pop("NextRA", None)
        self.Rules = fields.pop("Rules", None)
        for key, value in fields.items():
            setattr(self, key, value)


class _FakeLangProject:
    def __init__(self, styles):
        self.StylesOC = styles
        self.Guid = "11111111-2222-3333-4444-555555555555"
        self.Name = "Ejagham Mini"


class _FakeCache:
    def __init__(self, styles):
        self.LangProject = _FakeLangProject(styles)


class _FakeStStyles:
    """flexicon StStyleOperations double: CopyFromStyle clones into the
    target sheet (sharing BasedOn/Next refs, like clone_properties)."""

    def __init__(self, project, fail=False, noop=False):
        self._project = project
        self.fail = fail
        self.noop = noop
        self.copied = []

    def CopyFromStyle(self, source_style, name=None, guid=None):
        if self.fail:
            raise RuntimeError("IStStyleFactory unavailable")
        clone = _FakeStyle(
            name or source_style.Name,
            guid=guid or "99999999-8888-7777-6666-555555555555",
            built_in=getattr(source_style, "IsBuiltIn", None),
            ShortName=source_style.ShortName,
            Type=source_style.Type,
            Context=source_style.Context,
            Structure=source_style.Structure,
            Function=source_style.Function,
            UserLevel=source_style.UserLevel,
            IsPublishedTextStyle=source_style.IsPublishedTextStyle,
            IsFootnoteStyle=source_style.IsFootnoteStyle,
            BasedOnRA=source_style.BasedOnRA,
            NextRA=source_style.NextRA,
            Rules=source_style.Rules,
        )
        self.copied.append(clone.Name)
        if not self.noop:
            self._project.Cache.LangProject.StylesOC.append(clone)
        return clone

    def GetSyncableProperties(self, style):
        return {
            "Guid": style.Guid, "Name": style.Name,
            "ShortName": style.ShortName, "Type": style.Type,
            "Context": style.Context, "Structure": style.Structure,
            "Function": style.Function, "UserLevel": style.UserLevel,
            "IsPublishedTextStyle": style.IsPublishedTextStyle,
            "IsFootnoteStyle": style.IsFootnoteStyle,
            "IsBuiltIn": getattr(style, "IsBuiltIn", False),
            "BasedOnGuid": getattr(style.BasedOnRA, "Guid", None),
            "NextGuid": getattr(style.NextRA, "Guid", None),
        }

    def ApplySyncableProperties(self, style, props, ws_map=None,
                                fill_gaps=False):
        for key, value in props.items():
            setattr(style, key, value)


class _FakeProject:
    def __init__(self, styles):
        if styles and isinstance(styles[0], str):
            styles = [_FakeStyle(n) for n in styles]
        self.Cache = _FakeCache(list(styles))
        self.StStyles = _FakeStStyles(self)

    @property
    def style_names(self):
        return [s.Name for s in self.Cache.LangProject.StylesOC]


def test_user_style_missing_on_target_is_created_not_dropped():
    source = _FakeProject(["Normal", "MyCustomGloss"])
    target = _FakeProject(["Normal", "Headword"])
    dropped: list[DroppedItemRecord] = []
    result = transfer_user_styles(source, target, dropped)
    assert result["created"] == ["MyCustomGloss"]
    assert "MyCustomGloss" in target.style_names
    assert dropped == []


def test_stock_style_present_on_target_is_linked_not_duplicated():
    source = _FakeProject([_FakeStyle("Normal", built_in=True)])
    target = _FakeProject([_FakeStyle("Normal", built_in=True,
                                       guid="22222222-3333-4444-5555-666666666666")])
    dropped: list[DroppedItemRecord] = []
    result = transfer_user_styles(source, target, dropped)
    assert result["created"] == []
    assert result["linked"] == ["Normal"]
    assert target.style_names == ["Normal"]
    assert dropped == []


def test_built_in_absent_on_target_is_reported_not_created():
    source = _FakeProject([_FakeStyle("Normal", built_in=True),
                           _FakeStyle("StockOnly", built_in=True)])
    target = _FakeProject([_FakeStyle("Normal", built_in=True)])
    dropped: list[DroppedItemRecord] = []
    result = transfer_user_styles(source, target, dropped)
    assert result["created"] == []
    assert "StockOnly" not in target.style_names
    assert [d.item_name for d in dropped] == ["StockOnly"]
    assert "built-in" in dropped[0].reason


def test_preview_plans_create_without_writing_or_dropping():
    source = _FakeProject(["OnlyOnSource"])
    target = _FakeProject(["Stock"])
    ctx = SimpleNamespace()
    dropped: list[DroppedItemRecord] = []
    plan = plan_user_styles(source, target, dropped, context=ctx)
    assert plan["create"] == ["OnlyOnSource"]
    assert dropped == []
    assert target.style_names == ["Stock"]
    assert "Stock" in ctx._styles_target_baseline_names
    assert "OnlyOnSource" in ctx._styles_transfer_names


def test_divergent_same_name_under_link_keeps_target_and_reports():
    source = _FakeProject([_FakeStyle("Gloss", built_in=False, Type=1)])
    target = _FakeProject([_FakeStyle("Gloss", built_in=False, Type=0)])
    for run in (plan_user_styles, transfer_user_styles):
        dropped: list[DroppedItemRecord] = []
        result = run(source, target, dropped)
        assert result["diverged"] == {"Gloss": ("Type",)}
        assert len(dropped) == 1
        assert "Type" in dropped[0].reason
        assert "link" in dropped[0].reason
    assert target.Cache.LangProject.StylesOC[0].Type == 0


def test_divergent_same_name_under_overwrite_applies_source():
    source = _FakeProject([_FakeStyle("Gloss", built_in=False, Type=1,
                                       Rules={"font": "Charis"})])
    target = _FakeProject([_FakeStyle("Gloss", built_in=False, Type=0)])
    dropped: list[DroppedItemRecord] = []
    result = transfer_user_styles(
        source, target, dropped, conflict_mode=ConflictMode.OVERWRITE)
    assert result["updated"] == ["Gloss"]
    tgt = target.Cache.LangProject.StylesOC[0]
    assert tgt.Type == 1
    assert tgt.Rules == {"font": "Charis"}
    assert dropped == []


def test_divergent_same_name_under_update_never_blanks_target():
    source = _FakeProject([_FakeStyle("Gloss", built_in=False, Type=1,
                                       ShortName="")])
    target = _FakeProject([_FakeStyle("Gloss", built_in=False, Type=0,
                                       ShortName="G")])
    dropped: list[DroppedItemRecord] = []
    transfer_user_styles(source, target, dropped,
                         conflict_mode=ConflictMode.UPDATE)
    tgt = target.Cache.LangProject.StylesOC[0]
    assert tgt.Type == 1
    assert tgt.ShortName == "G"
    assert dropped == []


def test_based_on_chain_of_user_styles_rewired_by_name():
    normal_src = _FakeStyle("Normal", built_in=True)
    parent_src = _FakeStyle("ParentGloss", built_in=False,
                             BasedOnRA=normal_src)
    child_src = _FakeStyle("ChildGloss", built_in=False,
                            BasedOnRA=parent_src, NextRA=parent_src)
    source = _FakeProject([normal_src, parent_src, child_src])
    normal_tgt = _FakeStyle("Normal", built_in=True,
                             guid="22222222-3333-4444-5555-666666666666")
    target = _FakeProject([normal_tgt])
    dropped: list[DroppedItemRecord] = []
    result = transfer_user_styles(source, target, dropped)
    assert sorted(result["created"]) == ["ChildGloss", "ParentGloss"]
    by_name = {s.Name: s for s in target.Cache.LangProject.StylesOC}
    # Refs point at TARGET objects, never the source project's.
    assert by_name["ParentGloss"].BasedOnRA is normal_tgt
    assert by_name["ChildGloss"].BasedOnRA is by_name["ParentGloss"]
    assert by_name["ChildGloss"].NextRA is by_name["ParentGloss"]
    assert dropped == []


def test_based_on_absent_on_target_is_reported_and_cleared():
    ghost = _FakeStyle("Ghost", built_in=True)
    source = _FakeProject([_FakeStyle("Orphan", built_in=False,
                                       BasedOnRA=ghost)])
    target = _FakeProject(["Normal"])
    dropped: list[DroppedItemRecord] = []
    transfer_user_styles(source, target, dropped)
    orphan = [s for s in target.Cache.LangProject.StylesOC
              if s.Name == "Orphan"][0]
    assert orphan.BasedOnRA is None
    assert len(dropped) == 1
    assert "Ghost" in dropped[0].reason


def test_create_failure_is_reported_never_silent():
    source = _FakeProject(["MyCustomGloss"])
    target = _FakeProject(["Normal"])
    target.StStyles.fail = True
    dropped: list[DroppedItemRecord] = []
    result = transfer_user_styles(source, target, dropped)
    assert result["failed"] == ["MyCustomGloss"]
    assert len(dropped) == 1
    assert "WRITE_FAILED" in dropped[0].reason


def test_create_noop_is_caught_by_readback():
    source = _FakeProject(["MyCustomGloss"])
    target = _FakeProject(["Normal"])
    target.StStyles.noop = True
    dropped: list[DroppedItemRecord] = []
    result = transfer_user_styles(source, target, dropped)
    assert result["created"] == []
    assert result["failed"] == ["MyCustomGloss"]
    assert len(dropped) == 1


def test_missing_ststyles_surface_is_reported():
    source = _FakeProject(["MyCustomGloss"])
    target = _FakeProject(["Normal"])
    del target.StStyles
    dropped: list[DroppedItemRecord] = []
    result = transfer_user_styles(source, target, dropped)
    assert result["failed"] == ["MyCustomGloss"]
    assert "StStyleOperations" in dropped[0].reason


def test_compare_styles_by_name_flags_missing_and_diverged():
    source = [_FakeStyle("Normal", built_in=True),
              _FakeStyle("Gloss", built_in=False, Type=1),
              _FakeStyle("Missing", built_in=False)]
    target = [_FakeStyle("Normal", built_in=True,
                          guid="22222222-3333-4444-5555-666666666666"),
              _FakeStyle("Gloss", built_in=False, Type=0)]
    result = compare_styles_by_name(source, target)
    assert result["missing"] == ["Missing"]
    assert result["diverged"] == {"Gloss": ("Type",)}
    assert result["matched"] == ["Normal"]


def test_comparator_covers_based_on_next_and_rules():
    base = _FakeStyle("Normal", built_in=True)
    other = _FakeStyle("Headword", built_in=True)
    src = _FakeStyle("Gloss", built_in=False, BasedOnRA=base, NextRA=base,
                      Rules={"i10": 12})
    tgt = _FakeStyle("Gloss", built_in=False, BasedOnRA=other, NextRA=None,
                      Rules={"i10": 10})
    result = compare_styles_by_name([src], [tgt])
    assert set(result["diverged"]["Gloss"]) == {"BasedOn", "Next", "Rules"}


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


def test_named_style_transferred_by_this_run_is_not_dangling():
    # The run names a user style absent from the target baseline but
    # planned/confirmed for transfer by this run: not dangling, in
    # Preview (planned) and Move (created) alike.
    source = _FakeProject(["MissingStyle"])
    target = _FakeProject(["Normal"])
    ctx = SimpleNamespace()
    dropped: list[DroppedItemRecord] = []
    plan_user_styles(source, target, dropped, context=ctx)
    report_missing_named_styles_in_tss(
        _FakeTss(), target, owner_kind="LexEntryRef", owner_guid="ref-guid",
        owner_label="Complex Form", field_name="Summary",
        dropped=dropped, context=ctx)
    assert dropped == []
