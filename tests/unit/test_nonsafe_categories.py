"""Non-_safe silent-failure sites in Lib/categories.py must reach a sink.

Principle: a failure that never reaches ``dropped``/``exec_skips`` is a bug.
Representative host-free coverage: fake ops raising, asserting the record /
Skip lands (or the failure re-raises for the planner's enumerate Skip when
no sink is wired), with control flow otherwise preserved.
"""
from __future__ import annotations

import types

import pytest

from gramtrans.Lib import categories
from gramtrans.Lib.models import GrammarCategory, Selection

SEL = Selection(categories={})


def _ctx(source=None, *, dropped=True, exec_skips=False):
    ctx = types.SimpleNamespace(source_handle=source)
    if dropped:
        ctx._dropped = []
    if exec_skips:
        ctx._exec_skips = []
    return ctx


class _RaisingMS:
    def get_String(self, handle):  # noqa: N802 -- LCM shape
        raise RuntimeError("ms exploded")


class _MS:
    def __init__(self, by_handle=None):
        self._by_handle = dict(by_handle or {})

    def get_String(self, handle):  # noqa: N802
        return types.SimpleNamespace(Text=self._by_handle.get(handle, ""))

    def set_String(self, handle, tss):  # noqa: N802
        self._by_handle[handle] = tss.Text if hasattr(tss, "Text") else tss


# --- _compare_multistring_per_ws (613/618) -----------------------------------

def test_compare_unreadable_alt_reports_via_on_error():
    errors = []
    gaps, conflicts = categories._compare_multistring_per_ws(
        _RaisingMS(), _MS({1: "x"}), [("en", 1)],
        on_error=lambda ws, side, exc: errors.append((ws, side, str(exc))))
    assert errors == [("en", "source", "ms exploded")]
    assert gaps == [] and conflicts == []

    errors.clear()
    gaps, _ = categories._compare_multistring_per_ws(
        _MS({1: "src"}), _RaisingMS(), [("en", 1)],
        on_error=lambda ws, side, exc: errors.append((ws, side)))
    assert errors == [("en", "target")]
    assert gaps == [(1, "src")]  # control flow preserved


def test_compare_unreadable_alt_reraises_without_on_error():
    with pytest.raises(RuntimeError, match="ms exploded"):
        categories._compare_multistring_per_ws(
            _RaisingMS(), _MS(), [("en", 1)])


# --- _copy_multistrings_ws_mapped unmapped WS (1864) --------------------------

def _ws_project(pairs):
    ws = [types.SimpleNamespace(Id=i, Handle=h) for i, h in pairs]
    return types.SimpleNamespace(
        WritingSystems=types.SimpleNamespace(GetAll=lambda: list(ws)))


def test_copy_unmapped_ws_alternative_reaches_dropped():
    src = types.SimpleNamespace(Name=_MS({9: "orphan", 1: "kept"}))
    new = types.SimpleNamespace(Name=_MS())
    ctx = _ctx()
    categories._copy_multistrings_ws_mapped(
        src, new, ("Name",),
        source=_ws_project([("zz", 9), ("en", 1)]),
        target=_ws_project([("en", 1)]), ws_map={},
        read_text=lambda tss: tss.Text,
        make_string=lambda text, handle: types.SimpleNamespace(Text=text),
        context=ctx, category=GrammarCategory.STEM_NAMES,
        owner_guid="g1", owner_kind="MoStemName")
    assert new.Name.get_String(1).Text == "kept"  # rest still copies
    assert len(ctx._dropped) == 1
    rec = ctx._dropped[0]
    assert rec.owner_guid == "g1" and rec.field_name == "Name"
    assert "zz" in rec.reason and "not copied" in rec.reason


# --- _derive_complex_feature_type_refs (2545) + TypeRA divergence (2612) -----

def _derive_ctx(**kw):
    plan = types.SimpleNamespace(actions=[types.SimpleNamespace(
        source_guid="f1", category=GrammarCategory.INFLECTION_FEATURES)])
    source = types.SimpleNamespace(InflectionFeatures=types.SimpleNamespace(
        FeatureGetAll=lambda: (_ for _ in ()).throw(RuntimeError("boom"))))
    ctx = _ctx(source, **kw)
    ctx._run_plan = plan
    return ctx


def test_derive_type_ra_refs_failure_reaches_dropped():
    ctx = _derive_ctx()
    assert categories._derive_complex_feature_type_refs(ctx) == {}
    assert len(ctx._dropped) == 1
    assert ctx._dropped[0].field_name == "TypeRA"


def test_derive_type_ra_refs_failure_reraises_without_sink():
    with pytest.raises(RuntimeError, match="boom"):
        categories._derive_complex_feature_type_refs(
            _derive_ctx(dropped=False))


def test_type_ra_preview_move_divergence_appends_skip():
    ctx = types.SimpleNamespace(
        source_handle=object(),
        _run_plan=types.SimpleNamespace(
            expected_type_ra_writes=2, actions=()))
    skips = categories._run_complex_feature_type_ra_pass(ctx, object())
    assert len(skips) == 1
    assert skips[0].category is GrammarCategory.INFLECTION_FEATURES
    assert "promised 2" in skips[0].detail and "wrote 0" in skips[0].detail


# --- custom fields enumerate (2809/2841) --------------------------------------

def test_custom_fields_no_accessor_reports_not_empty():
    ctx = _ctx(object())
    assert categories.custom_fields_enumerate_source(ctx, SEL) == []
    assert len(ctx._dropped) == 1
    assert "CustomFields" in ctx._dropped[0].reason


def test_custom_fields_no_accessor_reraises_without_sink():
    with pytest.raises(AttributeError, match="CustomFields"):
        categories.custom_fields_enumerate_source(
            _ctx(object(), dropped=False), SEL)


def test_custom_fields_per_class_failure_reports_and_continues():
    def get_all(cls):
        if cls == "LexSense":
            raise RuntimeError("sense exploded")
        return [(5002, "Noun class")] if cls == "LexEntry" else []

    source = types.SimpleNamespace(
        CustomFields=types.SimpleNamespace(GetAllFields=get_all))
    ctx = _ctx(source)
    records = categories.custom_fields_enumerate_source(ctx, SEL)
    assert [r.name for r in records] == ["Noun class"]  # other classes kept
    assert len(ctx._dropped) == 1
    assert ctx._dropped[0].field_name == "LexSense"


# --- feat-struct-types enumerate (3339/3343, 3676/3680) -----------------------

@pytest.mark.parametrize("fn,system", [
    (categories.feature_struct_types_enumerate_source, "MsFeatureSystemOA"),
    (categories.phon_feat_types_enumerate_source, "PhFeatureSystemOA"),
])
def test_feat_struc_enumerate_cache_absent_reports(fn, system):
    ctx = _ctx(types.SimpleNamespace())  # no Cache
    assert fn(ctx, SEL) == ()
    assert len(ctx._dropped) == 1
    assert system in ctx._dropped[0].reason


@pytest.mark.parametrize("fn", [
    categories.feature_struct_types_enumerate_source,
    categories.phon_feat_types_enumerate_source,
])
def test_feat_struc_enumerate_failure_reraises_without_sink(fn):
    with pytest.raises(AttributeError, match="Cache"):
        fn(_ctx(types.SimpleNamespace(), dropped=False), SEL)


def test_feat_struc_enumerate_read_failure_reaches_exec_skips():
    class _Boom:
        @property
        def LangProject(self):  # noqa: N802
            raise RuntimeError("cache exploded")

    ctx = _ctx(types.SimpleNamespace(Cache=_Boom()),
               dropped=False, exec_skips=True)
    assert categories.feature_struct_types_enumerate_source(ctx, SEL) == ()
    assert len(ctx._exec_skips) == 1
    assert "cache exploded" in ctx._exec_skips[0].detail


# --- per-POS enumerate pass (4521/4703/4923) ----------------------------------

class _Pos:
    def __init__(self, guid, **colls):
        self.guid = guid
        for name, val in colls.items():
            setattr(self, name, val)


class _RaisingColl:
    def __iter__(self):
        raise RuntimeError("coll exploded")


def _pos_source(poses):
    return types.SimpleNamespace(POS=types.SimpleNamespace(
        GetAll=lambda recursive=True: list(poses)))


@pytest.mark.parametrize("fn,coll,category", [
    (categories.pos_inflectable_feats_enumerate_source,
     "InflectableFeatsRC", GrammarCategory.POS_INFLECTABLE_FEATS),
    (categories.stem_names_enumerate_source,
     "StemNamesOC", GrammarCategory.STEM_NAMES),
    (categories.exception_features_enumerate_source,
     "ExceptionFeaturesOC", GrammarCategory.EXCEPTION_FEATURES),
])
def test_per_pos_enumerate_failure_reports_and_continues(fn, coll, category):
    good_item = object()
    poses = [_Pos("bad-pos", **{coll: _RaisingColl()}),
             _Pos("good-pos", **{coll: [good_item]})]
    ctx = _ctx(_pos_source(poses))
    results = fn(ctx, SEL)
    assert len(results) == 1  # good POS still enumerated
    assert len(ctx._dropped) == 1
    rec = ctx._dropped[0]
    assert rec.owner_guid == "bad-pos" and rec.field_name == coll


@pytest.mark.parametrize("fn,coll", [
    (categories.pos_inflectable_feats_enumerate_source, "InflectableFeatsRC"),
    (categories.stem_names_enumerate_source, "StemNamesOC"),
    (categories.exception_features_enumerate_source, "ExceptionFeaturesOC"),
])
def test_per_pos_enumerate_failure_reraises_without_sink(fn, coll):
    poses = [_Pos("bad-pos", **{coll: _RaisingColl()})]
    with pytest.raises(RuntimeError, match="coll exploded"):
        fn(_ctx(_pos_source(poses), dropped=False), SEL)


# --- thesaurus ancestors (11674/11696) ----------------------------------------

def test_thesaurus_ancestors_failure_reports_via_on_error():
    anc = types.SimpleNamespace(guid="p")
    leaf = types.SimpleNamespace(guid="c")
    decision = types.SimpleNamespace(ancestors_to_create=(anc, leaf))
    errors = []

    def boom(target):
        raise RuntimeError("list exploded")

    spec = types.SimpleNamespace(target_list_path=boom)
    assert categories._thesaurus_new_ancestors(
        decision, spec, object(), {},
        on_error=lambda exc: errors.append(str(exc))) == ()
    assert errors == ["list exploded"]


# --- multistring alts/tss (15656/15676) ---------------------------------------

@pytest.mark.parametrize("fn", [
    categories._multistring_alts_by_ws_id,
    categories._multistring_tss_by_ws_id,
])
def test_multistring_unreadable_alt_reports_via_on_error(fn):
    errors = []
    assert fn(_RaisingMS(), {1: "en"},
              on_error=lambda ws, exc: errors.append((ws, str(exc)))) == {}
    assert errors == [("en", "ms exploded")]


@pytest.mark.parametrize("fn", [
    categories._multistring_alts_by_ws_id,
    categories._multistring_tss_by_ws_id,
])
def test_multistring_unreadable_alt_reraises_without_on_error(fn):
    with pytest.raises(RuntimeError, match="ms exploded"):
        fn(_RaisingMS(), {1: "en"})


# --- sink helper ---------------------------------------------------------------

def test_report_silent_failure_unwired_returns_false():
    assert categories._report_silent_failure(
        None, category=GrammarCategory.STEMS, owner_kind="X",
        owner_guid="g", field_name="F", reason="r") is False
