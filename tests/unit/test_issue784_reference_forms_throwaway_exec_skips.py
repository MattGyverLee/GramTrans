"""Issue #784 -- ReferenceFormsOC completion reaches exec_skips with throwaway dropped=[]."""
from __future__ import annotations

from types import SimpleNamespace

import test_038_enrichment_executor as base
from test_038_enrichment_executor import (  # noqa: F401
    _offline_tsstrings,
    _patch_guid,
)

from gramtrans.Lib import transfer
from gramtrans.Lib.models import GrammarCategory, RunContext, SkipReason


class _Obj:
    def __init__(self, guid):
        self.guid = guid
        self.Guid = guid


class _Spec(_Obj):
    def __init__(self, guid, feat, val):
        super().__init__(guid)
        self.FeatureRA = feat
        self.ValueRA = val


class _Struc(base._FakeChild):
    def __init__(self, guid, type_obj=None, specs=()):
        super().__init__(guid)
        self.TypeRA = type_obj
        self.FeatureSpecsOC = base._FakeOwningCollection(specs)


def _src_pos(struc):
    return base._FakePOS("pos-1", ReferenceFormsOC=[struc])


def _source_struc():
    return _Struc("fs-1", _Obj("type-1"), [
        _Spec("sp-1", _Obj("feat-1"), _Obj("val-1")),
        _Spec("sp-2", _Obj("feat-2"), _Obj("val-2")),
    ])


def _plan():
    return SimpleNamespace(
        actions=[SimpleNamespace(category=GrammarCategory.POS)],
        overwrites=[],
    )


def test_reference_form_completion_reaches_exec_skips_without_dropped():
    """Sibling #753: unwired collector, exec_skips only."""
    objects = {
        "fs-1": _Struc("fs-1"),
        "type-1": _Obj("type-1"),
        "feat-1": _Obj("feat-1"),
        "val-1": _Obj("val-1"),
        "feat-2": _Obj("feat-2"),
    }
    tgt = base._FakePOS("pos-1", ReferenceFormsOC=[objects["fs-1"]])
    source = base._FakeProject([_src_pos(_source_struc())])
    target = base._FakeProject([tgt], objects_by_guid=objects)
    ctx = RunContext(
        source_handle=source,
        source_project_name="src",
        source_project_path="/src",
        target_handle=target,
        target_project_name="tgt",
        target_project_path="/tgt",
        run_id="GT-test-784-a",
        started_at="2026-01-01T00:00:00",
    )
    exec_skips = []
    object.__setattr__(ctx, "_exec_skips", exec_skips)

    transfer._complete_reference_form_structs(
        _plan(), source, target, base._Sink(), dropped=None, context=ctx)

    assert len(exec_skips) == 1
    skip = exec_skips[0]
    assert skip.category == GrammarCategory.GRAM_CATEGORIES
    assert skip.reason == SkipReason.DEPENDENCY_UNRESOLVED
    assert "val-2" in skip.detail
    assert "ReferenceFormsOC.FeatureSpecsOC" in skip.detail


def test_reference_form_completion_reaches_exec_skips_with_throwaway_dropped():
    """#784: throwaway local dropped=[] must not hide exec_skips."""
    objects = {
        "fs-1": _Struc("fs-1"),
        "type-1": _Obj("type-1"),
        "feat-1": _Obj("feat-1"),
        "val-1": _Obj("val-1"),
        "feat-2": _Obj("feat-2"),
    }
    tgt = base._FakePOS("pos-1", ReferenceFormsOC=[objects["fs-1"]])
    source = base._FakeProject([_src_pos(_source_struc())])
    target = base._FakeProject([tgt], objects_by_guid=objects)
    ctx = RunContext(
        source_handle=source,
        source_project_name="src",
        source_project_path="/src",
        target_handle=target,
        target_project_name="tgt",
        target_project_path="/tgt",
        run_id="GT-test-784-b",
        started_at="2026-01-01T00:00:00",
    )
    exec_skips = []
    throwaway: list = []
    object.__setattr__(ctx, "_exec_skips", exec_skips)

    transfer._complete_reference_form_structs(
        _plan(), source, target, base._Sink(),
        dropped=throwaway, context=ctx)

    assert throwaway == []
    assert len(exec_skips) == 1
    assert "val-2" in exec_skips[0].detail


def test_reference_form_completion_prefers_context_dropped_over_exec_skips():
    objects = {
        "fs-1": _Struc("fs-1"),
        "type-1": _Obj("type-1"),
        "feat-1": _Obj("feat-1"),
        "val-1": _Obj("val-1"),
        "feat-2": _Obj("feat-2"),
    }
    tgt = base._FakePOS("pos-1", ReferenceFormsOC=[objects["fs-1"]])
    source = base._FakeProject([_src_pos(_source_struc())])
    target = base._FakeProject([tgt], objects_by_guid=objects)
    ctx = RunContext(
        source_handle=source,
        source_project_name="src",
        source_project_path="/src",
        target_handle=target,
        target_project_name="tgt",
        target_project_path="/tgt",
        run_id="GT-test-784-c",
        started_at="2026-01-01T00:00:00",
    )
    wired: list = []
    exec_skips: list = []
    object.__setattr__(ctx, "_dropped", wired)
    object.__setattr__(ctx, "_exec_skips", exec_skips)

    transfer._complete_reference_form_structs(
        _plan(), source, target, base._Sink(), dropped=None, context=ctx)

    assert len(wired) == 1
    assert wired[0].field_name == "ReferenceFormsOC.FeatureSpecsOC"
    assert exec_skips == []