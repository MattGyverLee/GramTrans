"""Non-``_safe`` failure class, preview + merge_preview leg.

Principle: a swallowed read failure that never reaches
``dropped``/``exec_skips`` (or, for render/merge-preview surfaces, the
lines/notes the user actually sees) is a bug -- Preview promises a
transfer Move will not make, or a diff presents an unread target as
empty. Each test drives one representative site host-free and asserts
the failure lands in the sink with control flow preserved (same return
value / continue), plus the discrimination negatives: a cast failing
on a non-inflectional MSA, or a closed-value cast failing on a complex
value that then reads fine, is NOT a loss and must not report.
"""
from __future__ import annotations

from types import SimpleNamespace

from gramtrans.Lib import categories, merge_preview, preview
from gramtrans.Lib.models import (
    GrammarCategory,
    PlannedAction,
    RunContext,
    RunPlan,
    Selection,
    WSMapping,
)


def _ctx(source=None, target=None):
    return RunContext(
        source_handle=source, source_project_name="S", source_project_path="",
        target_handle=target, target_project_name="T", target_project_path="",
        run_id="GT-20261229-000000", started_at="2026-12-29T00:00:00",
    )


def _fields(dropped):
    return [d.field_name for d in dropped]


# ---------------------------------------------------------------------------
# _attach_created_pos_children
# ---------------------------------------------------------------------------

def _pos_action(guid="pos-1"):
    return PlannedAction(category=GrammarCategory.GRAM_CATEGORIES,
                         source_guid=guid, intended_target_guid=guid,
                         summary="Numeral")


def test_attach_gather_failure_reaches_dropped():
    class _Boom:
        class POS:
            @staticmethod
            def GetAll(recursive=True):
                raise RuntimeError("boom")

    dropped = []
    actions = [_pos_action()]
    preview._attach_created_pos_children(
        actions, _ctx(_Boom(), object()), dropped=dropped)
    assert actions[0].owned_children == ()
    assert _fields(dropped) == ["OwnedChildren"]
    assert dropped[0].owner_guid == "pos-1"
    assert "boom" in dropped[0].reason


def test_attach_projection_failure_reaches_dropped(monkeypatch):
    src_pos = SimpleNamespace(guid="pos-1")
    source = SimpleNamespace(
        POS=SimpleNamespace(GetAll=lambda recursive=True: [src_pos]))

    def _boom(pos, context):
        raise RuntimeError("project boom")

    monkeypatch.setattr(categories, "project_created_pos_children", _boom)
    dropped = []
    actions = [_pos_action()]
    preview._attach_created_pos_children(
        actions, _ctx(source, object()), dropped=dropped)
    assert actions[0].owned_children == ()
    assert _fields(dropped) == ["OwnedChildren"]
    assert "project boom" in dropped[0].reason


# ---------------------------------------------------------------------------
# build_run_plan: config views / struct-type FeaturesRS / ref-repoint
# ---------------------------------------------------------------------------

class _FakeProject:
    def __init__(self, entries=()):
        self.LangProject = SimpleNamespace(
            LexDbOA=SimpleNamespace(EntriesOC=list(entries)))
        self.POS = SimpleNamespace(
            GetAll=lambda recursive=True: [],
            GetSyncableProperties=lambda pos: {},
            GetAffixSlots=lambda pos: [],
        )
        self.MorphRules = SimpleNamespace(
            GetAllAffixTemplatesForPOS=lambda pos: [],
            GetSyncableProperties=lambda tpl: {},
        )


def _plan(selection=None):
    src, tgt = _FakeProject(), _FakeProject()
    return preview.build_run_plan(
        _ctx(src, tgt), selection or Selection(categories={}),
        WSMapping(entries=()), src, tgt)


def test_build_run_plan_config_view_failure_reaches_dropped():
    # Fake handles expose no project path, so plan_config_views raises;
    # that used to be fully silent (no log, no record).
    plan = _plan()
    records = [d for d in plan.dropped_items
               if d.field_name == "ConfigurationSettings"]
    assert len(records) == 1
    assert records[0].severity == "warning"
    assert plan.config_view_records == ()


def test_build_run_plan_struct_type_gather_failure_reaches_dropped(monkeypatch):
    def _boom(context, selection, actions):
        raise RuntimeError("struct boom")

    monkeypatch.setattr(
        categories, "gather_struct_type_feature_refs", _boom)
    plan = _plan()
    records = [d for d in plan.dropped_items if d.field_name == "FeaturesRS"]
    assert len(records) == 1
    assert "struct boom" in records[0].reason
    assert plan.struct_type_feature_refs == {}


def test_build_run_plan_ref_repoint_failure_reaches_dropped(monkeypatch):
    def _boom(source, target, selection):
        raise RuntimeError("repoint boom")

    monkeypatch.setattr(categories, "compute_ref_repoints", _boom)
    plan = _plan(Selection(categories={}, repoint_stale_refs=True))
    records = [d for d in plan.dropped_items
               if d.field_name == "MsEnvPartOfSpeechRA/MorphTypeRA"]
    assert len(records) == 1
    assert "repoint boom" in records[0].reason


# ---------------------------------------------------------------------------
# _target_pos_present / render_feature_category_links
# ---------------------------------------------------------------------------

def test_target_pos_present_probe_failure_is_reported_not_silent(monkeypatch):
    def _boom(target, pos_guid, **kw):
        raise RuntimeError("probe boom")

    monkeypatch.setattr(preview, "_target_pos_for_source_guid", _boom)
    errors = []
    plan = SimpleNamespace(actions=())
    # Fail-open True preserved; the failure reaches the render sink.
    assert preview._target_pos_present(
        object(), plan, "pos-1", errors=errors) is True
    assert len(errors) == 1 and "probe boom" in errors[0]


def test_render_feature_category_links_surfaces_pos_probe_failure(monkeypatch):
    def _boom(target, pos_guid, **kw):
        raise RuntimeError("probe boom")

    monkeypatch.setattr(preview, "_target_pos_for_source_guid", _boom)
    monkeypatch.setattr(
        preview, "_target_pos_infl_feat_guids", lambda *a, **kw: None)
    monkeypatch.setattr(
        preview, "_target_feature_present", lambda *a, **kw: True)
    ctx = _ctx(object(), object())
    plan = RunPlan(context=ctx, selection=Selection(),
                   ws_mapping=WSMapping(entries=()),
                   feature_category_links={"pos-1": ["feat-1"]})
    lines = preview.render_feature_category_links(plan)
    assert any("WARNING" in ln and "probe boom" in ln for ln in lines)
    assert any("Link" in ln for ln in lines)


# ---------------------------------------------------------------------------
# Cast-path fakes for the MSA binding producers
# ---------------------------------------------------------------------------

class _Raw:
    def __init__(self, guid, class_name, **payload):
        self.guid = guid
        self._class_name = class_name
        self._payload = payload


class _CmView:
    def __init__(self, raw):
        if raw._payload.get("guid_raises"):
            raise RuntimeError("guid boom")
        self.Guid = raw.guid
        self.ClassName = raw._class_name


def _icm(raw):
    return _CmView(raw)


class _EntryView:
    def __init__(self, raw):
        self._raw = raw

    @property
    def MorphoSyntaxAnalysesOC(self):
        exc = self._raw._payload.get("msas_raises")
        if exc:
            raise exc
        return list(self._raw._payload.get("msas", []))

    @property
    def AlternateFormsOS(self):
        exc = self._raw._payload.get("forms_raises")
        if exc:
            raise exc
        return list(self._raw._payload.get("forms", []))

    @property
    def LexemeFormOA(self):
        exc = self._raw._payload.get("lexeme_raises")
        if exc:
            raise exc
        return self._raw._payload.get("lexeme")


def _entry_cast(raw):
    if raw._payload.get("entry_raises"):
        raise RuntimeError("entry boom")
    return _EntryView(raw)


def _source(entries):
    return SimpleNamespace(LangProject=SimpleNamespace(
        LexDbOA=SimpleNamespace(EntriesOC=list(entries))))


# --- slot bindings ---

def _slot_casts(monkeypatch):
    def _infl(raw):
        if raw._class_name != "MoInflAffMsa":
            raise TypeError("not IMoInflAffMsa")
        exc = raw._payload.get("slots_raises")
        if exc:
            raise exc
        return SimpleNamespace(SlotsRC=list(raw._payload.get("slots", [])))

    monkeypatch.setattr(
        preview, "_resolve_slot_binding_casts",
        lambda entry_list: (_entry_cast, _infl, _icm))


def test_slot_bindings_entry_cast_failure_reaches_dropped(monkeypatch):
    _slot_casts(monkeypatch)
    entry = _Raw("entry-1", "LexEntry", entry_raises=True)
    dropped, bindings = [], {}
    preview._populate_msa_slot_bindings(
        _source([entry]), bindings, dropped=dropped)
    assert bindings == {}
    assert _fields(dropped) == ["MorphoSyntaxAnalysesOC"]


def test_slot_bindings_infl_msa_slots_failure_reaches_dropped(monkeypatch):
    _slot_casts(monkeypatch)
    msa = _Raw("msa-1", "MoInflAffMsa",
               slots_raises=RuntimeError("slots boom"))
    entry = _Raw("entry-1", "LexEntry", msas=[msa])
    dropped, bindings = [], {}
    preview._populate_msa_slot_bindings(
        _source([entry]), bindings, dropped=dropped)
    assert bindings == {}
    assert _fields(dropped) == ["SlotsRC"]
    assert dropped[0].item_guid == "msa-1"


def test_slot_bindings_stem_msa_discrimination_is_silent(monkeypatch):
    _slot_casts(monkeypatch)
    msa = _Raw("msa-1", "MoStemMsa")
    entry = _Raw("entry-1", "LexEntry", msas=[msa])
    dropped, bindings = [], {}
    preview._populate_msa_slot_bindings(
        _source([entry]), bindings, dropped=dropped)
    assert bindings == {} and dropped == []


# --- _read_feat_struc_live ---

class _StrucView:
    def __init__(self, raw):
        exc = raw._payload.get("specs_raises")
        if exc:
            raise exc
        self.FeatureSpecsOC = list(raw._payload.get("specs", []))
        self._raw = raw

    @property
    def TypeRA(self):
        exc = self._raw._payload.get("type_raises")
        if exc:
            raise exc
        return self._raw._payload.get("type")


def _closed_cast(raw):
    if raw._class_name != "FsClosedValue":
        raise TypeError("not IFsClosedValue")
    return SimpleNamespace(FeatureRA=raw._payload.get("feature"),
                           ValueRA=raw._payload.get("value"))


def _complex_cast(raw):
    if raw._class_name != "FsComplexValue":
        raise TypeError("not IFsComplexValue")
    exc = raw._payload.get("feature_raises")
    if exc:
        # ValueOA reads fine; FeatureRA is the failing read.
        class _View:
            ValueOA = raw._payload.get("nested")

            @property
            def FeatureRA(self):
                raise exc
        return _View()
    return SimpleNamespace(ValueOA=raw._payload.get("nested"),
                           FeatureRA=raw._payload.get("feature"))


_CASTS = (_StrucView, _closed_cast, _complex_cast)
_guid_of = lambda obj: getattr(obj, "guid", "") or ""  # noqa: E731


def _closed_spec(guid="spec-1"):
    return _Raw(guid, "FsClosedValue",
                feature=_Raw("feat-1", "FsClosedFeature"),
                value=_Raw("val-1", "FsSymFeatVal"))


def test_read_feat_struc_specs_failure_reaches_dropped():
    struc = _Raw("struc-1", "FsFeatStruc",
                 specs_raises=RuntimeError("specs boom"))
    dropped = []
    result = preview._read_feat_struc_live(
        struc, _CASTS, _guid_of, dropped=dropped, owner_guid="msa-1",
        owner_kind="MoInflAffMsa", field_name="InflFeatsOA")
    # None preserved (caller reads it as empty) -- but no longer silent.
    assert result is None
    assert _fields(dropped) == ["InflFeatsOA"]
    assert dropped[0].owner_guid == "msa-1"
    assert "specs boom" in dropped[0].reason


def test_read_feat_struc_negated_spec_reaches_dropped():
    spec = _Raw("spec-1", "FsNegatedValue")
    struc = _Raw("struc-1", "FsFeatStruc", specs=[spec])
    dropped = []
    result = preview._read_feat_struc_live(
        struc, _CASTS, _guid_of, dropped=dropped, owner_guid="msa-1",
        field_name="InflFeatsOA")
    # Empty-value row preserved for the consumer, plus a Preview record.
    assert result["specs"][0]["value"] == ""
    assert _fields(dropped) == ["InflFeatsOA"]
    assert dropped[0].item_guid == "spec-1"


def test_read_feat_struc_complex_ok_is_silent():
    nested = _Raw("struc-2", "FsFeatStruc", specs=[_closed_spec("spec-2")])
    spec = _Raw("spec-1", "FsComplexValue", nested=nested,
                feature=_Raw("feat-1", "FsComplexFeature"))
    struc = _Raw("struc-1", "FsFeatStruc", specs=[spec])
    dropped = []
    result = preview._read_feat_struc_live(
        struc, _CASTS, _guid_of, dropped=dropped, owner_guid="msa-1")
    assert result["specs"][0]["kind"] == "complex"
    assert dropped == []


def test_read_feat_struc_complex_feature_failure_reaches_dropped():
    nested = _Raw("struc-2", "FsFeatStruc", specs=[_closed_spec("spec-2")])
    spec = _Raw("spec-1", "FsComplexValue", nested=nested,
                feature_raises=RuntimeError("feature boom"))
    struc = _Raw("struc-1", "FsFeatStruc", specs=[spec])
    dropped = []
    result = preview._read_feat_struc_live(
        struc, _CASTS, _guid_of, dropped=dropped, owner_guid="msa-1",
        field_name="InflFeatsOA")
    assert result["specs"][0]["feature"] == ""
    assert len(dropped) == 1
    assert "feature boom" in dropped[0].reason


def test_read_feat_struc_type_failure_reaches_dropped():
    struc = _Raw("struc-1", "FsFeatStruc", specs=[_closed_spec()],
                 type_raises=RuntimeError("type boom"))
    dropped = []
    result = preview._read_feat_struc_live(
        struc, _CASTS, _guid_of, dropped=dropped, owner_guid="msa-1")
    assert result["type_guid"] == ""
    assert _fields(dropped) == ["TypeRA"]


def test_guid_or_report_failure_reaches_dropped():
    dropped = []
    assert preview._guid_or_report(
        _icm, _Raw("x", "MoInflAffMsa", guid_raises=True), dropped, None,
        owner_kind="MoInflAffMsa", field_name="InflFeatsOA") == ""
    assert _fields(dropped) == ["InflFeatsOA"]
    assert "guid boom" in dropped[0].reason


# --- infl-feat + feat-struc producers (cast path via the shared seam) ---

def _feat_casts(monkeypatch):
    def _infl(raw):
        if raw._class_name != "MoInflAffMsa":
            raise TypeError("not IMoInflAffMsa")
        exc = raw._payload.get("infl_raises")
        if exc:
            raise exc
        return SimpleNamespace(InflFeatsOA=raw._payload.get("struc"))

    monkeypatch.setattr(
        preview, "_resolve_msa_feat_casts",
        lambda entry_list: (_entry_cast, _infl, _icm,
                            _StrucView, _closed_cast, _complex_cast))


def test_infl_bindings_entry_failure_reaches_dropped(monkeypatch):
    _feat_casts(monkeypatch)
    entry = _Raw("entry-1", "LexEntry",
                 msas_raises=RuntimeError("msas boom"))
    dropped, bindings = [], {}
    preview._populate_msa_infl_feat_bindings(
        _source([entry]), bindings, dropped=dropped)
    assert bindings == {}
    assert _fields(dropped) == ["MorphoSyntaxAnalysesOC"]


def test_infl_bindings_infl_feats_failure_reaches_dropped(monkeypatch):
    _feat_casts(monkeypatch)
    msa = _Raw("msa-1", "MoInflAffMsa",
               infl_raises=RuntimeError("infl boom"))
    stem = _Raw("msa-2", "MoStemMsa")
    entry = _Raw("entry-1", "LexEntry", msas=[msa, stem])
    dropped, bindings = [], {}
    preview._populate_msa_infl_feat_bindings(
        _source([entry]), bindings, dropped=dropped)
    assert bindings == {}
    # Stem discrimination silent; only the infl failure reports.
    assert _fields(dropped) == ["InflFeatsOA"]
    assert dropped[0].item_guid == "msa-1"


def test_infl_bindings_unreadable_msa_guid_reaches_dropped(monkeypatch):
    _feat_casts(monkeypatch)
    struc = _Raw("struc-1", "FsFeatStruc", specs=[_closed_spec()])
    msa = _Raw("msa-1", "MoInflAffMsa", struc=struc, guid_raises=True)
    entry = _Raw("entry-1", "LexEntry", msas=[msa])
    dropped, bindings = [], {}
    preview._populate_msa_infl_feat_bindings(
        _source([entry]), bindings, dropped=dropped)
    assert bindings == {}  # never keyed under ""
    assert dropped and all(d.field_name == "InflFeatsOA" for d in dropped)


def test_feat_struc_bindings_owner_read_failures_reach_dropped(monkeypatch):
    _feat_casts(monkeypatch)
    entry = _Raw("entry-1", "LexEntry",
                 msas_raises=RuntimeError("msas boom"),
                 forms_raises=RuntimeError("forms boom"),
                 lexeme_raises=RuntimeError("lexeme boom"))
    dropped, bindings = [], {}
    preview._populate_msa_feat_struc_bindings(
        _source([entry]), bindings, dropped=dropped)
    assert bindings == {}
    assert _fields(dropped) == [
        "MorphoSyntaxAnalysesOC", "AlternateFormsOS", "LexemeFormOA"]


def test_feat_struc_bindings_entry_cast_failure_reaches_dropped(monkeypatch):
    _feat_casts(monkeypatch)
    entry = _Raw("entry-1", "LexEntry", entry_raises=True)
    dropped, bindings = [], {}
    preview._populate_msa_feat_struc_bindings(
        _source([entry]), bindings, dropped=dropped)
    assert bindings == {}
    assert _fields(dropped) == ["MorphoSyntaxAnalysesOC"]


def test_feat_struc_bindings_unreadable_owner_guid_reaches_dropped(monkeypatch):
    _feat_casts(monkeypatch)
    struc = _Raw("struc-1", "FsFeatStruc", specs=[_closed_spec()])
    msa = _Raw("msa-1", "MoStemMsa", guid_raises=True)
    # Concrete-owner read: duck attr on the raw object itself.
    msa.MsFeaturesOA = struc
    entry = _Raw("entry-1", "LexEntry", msas=[msa])
    dropped, bindings = [], {}
    preview._populate_msa_feat_struc_bindings(
        _source([entry]), bindings, dropped=dropped)
    assert bindings == {}
    assert "MsFeaturesOA" in _fields(dropped)


# ---------------------------------------------------------------------------
# _check_msa_pos_excluded_lossy
# ---------------------------------------------------------------------------

def test_check_msa_pos_unreadable_reaches_dropped_and_excluded_lossy():
    # Host-free: SIL.LCModel is absent, so the cast cannot run and the
    # class is unreadable -- the check must not silently pass.
    dropped, excluded = [], []
    preview._check_msa_pos_excluded_lossy(
        SimpleNamespace(), "entry-1", "word", object(), Selection(),
        excluded, dropped=dropped, msa_guid="msa-1")
    assert _fields(dropped) == ["PartOfSpeechRA"]
    assert len(excluded) == 1
    assert "may have no Part of Speech" in excluded[0].message


def test_check_msa_pos_stem_discrimination_is_silent():
    dropped, excluded = [], []
    preview._check_msa_pos_excluded_lossy(
        SimpleNamespace(ClassName="MoStemMsa"), "entry-1", "word",
        object(), Selection(), excluded, dropped=dropped)
    assert dropped == [] and excluded == []


# ---------------------------------------------------------------------------
# merge_preview.props_for -> meta_out note -> MergePreview.notes
# ---------------------------------------------------------------------------

def test_props_for_covered_failure_notes_via_meta_out():
    def _finder(handle, guid):
        raise RuntimeError("finder boom")

    meta = {}
    result = merge_preview.props_for(
        object(), "entry", "guid-1",
        ops_table={"entry": ("LexEntry", _finder, False, False)},
        meta_out=meta)
    assert result is None
    note = meta[merge_preview._READ_ERROR_META_KEY]
    assert "Could not read" in note and "finder boom" in note


def test_props_for_gap_failure_notes_via_meta_out():
    class _Exploding:
        def get_gap_object(self, category, guid):
            raise RuntimeError("gap boom")

    meta = {}
    result = merge_preview.props_for(
        _Exploding(), "slot", "guid-1",
        ops_table=merge_preview._PROPS_TABLE, meta_out=meta)
    assert result is None
    assert "gap boom" in meta[merge_preview._READ_ERROR_META_KEY]


def test_props_for_dedicated_reader_failure_notes_via_meta_out():
    class _Exploding:
        def __getattr__(self, name):
            raise RuntimeError("reader boom")

    meta = {}
    result = merge_preview.props_for(
        _Exploding(), "texts", "text-1", meta_out=meta)
    assert result is None
    assert "reader boom" in meta[merge_preview._READ_ERROR_META_KEY]


def test_props_for_inflection_feature_failure_notes_via_meta_out(monkeypatch):
    def _boom(handle, guid):
        raise RuntimeError("infl boom")

    monkeypatch.setattr(
        merge_preview, "_find_inflection_feature_or_value", _boom)
    meta = {}
    result = merge_preview.props_for(
        object(), "inflection_feature", "guid-1", meta_out=meta)
    assert result is None
    assert "infl boom" in meta[merge_preview._READ_ERROR_META_KEY]


def test_props_for_nested_gather_failure_notes_but_keeps_scalars(monkeypatch):
    obj = SimpleNamespace(guid="entry-1", _props={"Gloss": {"en": "g"}})
    ops = SimpleNamespace(GetSyncableProperties=lambda o: dict(o._props))
    handle = SimpleNamespace(LexEntry=ops)
    table = {"entry": ("LexEntry", lambda h, g: obj, False, False)}

    def _boom(handle, obj, notes):
        raise RuntimeError("nested boom")

    monkeypatch.setattr(merge_preview, "_gather_entry_nested", _boom)
    meta = {}
    result = merge_preview.props_for(
        handle, "entry", "entry-1", ops_table=table, meta_out=meta)
    assert result == {"Gloss": {"en": "g"}}
    assert "nested boom" in meta[merge_preview._READ_ERROR_META_KEY]


def test_preview_for_target_read_failure_is_not_blind_overwrite():
    src_obj = SimpleNamespace(guid="entry-1", _props={"Gloss": {"en": "new"}})
    src_ops = SimpleNamespace(
        GetSyncableProperties=lambda o: dict(o._props))
    source = SimpleNamespace(LexEntry=src_ops)

    def _finder(handle, guid):
        if handle is source:
            return src_obj
        raise RuntimeError("target boom")

    service = merge_preview.MergePreviewService(
        source, object(),
        ops_table={"entry": ("LexEntry", _finder, False, False)})
    preview_result = service.preview_for(
        "entry", "entry-1", "entry-1", "overwrite", merge_preview.OVERWRITE)
    assert any("Target: Could not read" in n and "target boom" in n
               for n in preview_result.notes)
