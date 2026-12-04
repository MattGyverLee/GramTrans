"""Issue #294: remaining Deferred Link ladder + latch deletion.

Covers full SCHEDULE, plan/apply for infl-feat / TypeRA / FeaturesRS /
late-rule / ref-repoint, Preview lines, dual-fire removal of residual
``_ensure_*`` stubs, and partial-failure continuation.
"""
from __future__ import annotations

import inspect
import types

from gramtrans.Lib import categories, deferred_links as dl, preview, transfer
from gramtrans.Lib.models import (
    GrammarCategory,
    RunContext,
    RunPlan,
    Selection,
    WSMapping,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _ctx(plan=None):
    ctx = RunContext(
        source_handle=object(),
        source_project_name="Src",
        source_project_path="/src", target_handle=object(),
        target_project_name="Tgt", target_project_path="/tgt",
        run_id="GT-20261204-294000", started_at="2026-12-04T00:00:00",
    )
    if plan is not None:
        object.__setattr__(ctx, "_run_plan", plan)
    object.__setattr__(ctx, "_exec_skips", [])
    object.__setattr__(ctx, "_dropped", [])
    object.__setattr__(ctx, "_ws_map", None)
    return ctx


# ---------------------------------------------------------------------------
# SCHEDULE + links_from_bindings
# ---------------------------------------------------------------------------

def test_schedule_is_full_ladder_after_294():
    assert dl.SCHEDULE == (
        dl.DeferredLinkKind.INFL_FEATURE_LINKS,
        dl.DeferredLinkKind.MSA_SLOTS,
        dl.DeferredLinkKind.MSA_INFL_FEATS,
        dl.DeferredLinkKind.OWNER_FEAT_STRUCS,
        dl.DeferredLinkKind.MATCHED_NC_SEGMENTS,
        dl.DeferredLinkKind.ENTRYREF_CREATE,
        dl.DeferredLinkKind.ENTRYREF_WIRE,
        dl.DeferredLinkKind.COMPLEX_FEATURE_TYPE_RA,
        dl.DeferredLinkKind.STRUCT_TYPE_FEATURES_RS,
        dl.DeferredLinkKind.LATE_RULE_REFS,
        dl.DeferredLinkKind.REF_REPOINT,
    )
    assert dl.SCHEDULE.index(dl.DeferredLinkKind.ENTRYREF_WIRE) < (
        dl.SCHEDULE.index(dl.DeferredLinkKind.COMPLEX_FEATURE_TYPE_RA))
    assert dl.SCHEDULE.index(dl.DeferredLinkKind.COMPLEX_FEATURE_TYPE_RA) < (
        dl.SCHEDULE.index(dl.DeferredLinkKind.STRUCT_TYPE_FEATURES_RS))
    assert dl.SCHEDULE.index(dl.DeferredLinkKind.STRUCT_TYPE_FEATURES_RS) < (
        dl.SCHEDULE.index(dl.DeferredLinkKind.LATE_RULE_REFS))
    assert dl.SCHEDULE.index(dl.DeferredLinkKind.LATE_RULE_REFS) < (
        dl.SCHEDULE.index(dl.DeferredLinkKind.REF_REPOINT))


def test_links_from_bindings_emits_remaining_kinds():
    links = dl.links_from_bindings(
        feature_category_links={"pos-1": ["feat-a", "feat-b"]},
        complex_feature_type_refs={"cfeat-1": "type-1"},
        struct_type_feature_refs={
            "type-1": {
                "system": "ms",
                "label": "Verb",
                "members": (("feat-a", "A"), ("feat-b", "B")),
            },
        },
        include_late_rule_refs=True,
        include_ref_repoint=True,
        ref_repoint_rows=(
            ("allo-1", "allo", "repoint", types.SimpleNamespace(guid="pos-9"),
             object()),
        ),
    )
    kinds = [link.kind for link in links]
    assert dl.DeferredLinkKind.INFL_FEATURE_LINKS in kinds
    assert dl.DeferredLinkKind.COMPLEX_FEATURE_TYPE_RA in kinds
    assert dl.DeferredLinkKind.STRUCT_TYPE_FEATURES_RS in kinds
    assert dl.DeferredLinkKind.LATE_RULE_REFS in kinds
    assert dl.DeferredLinkKind.REF_REPOINT in kinds
    infl = next(link for link in links
                if link.kind is dl.DeferredLinkKind.INFL_FEATURE_LINKS)
    assert infl.owner_guid == "pos-1"
    assert infl.endpoint_guids == ("feat-a", "feat-b")
    ra = next(link for link in links
              if link.kind is dl.DeferredLinkKind.COMPLEX_FEATURE_TYPE_RA)
    assert ra.owner_guid == "cfeat-1"
    assert ra.endpoint_guids == ("type-1",)
    rs = next(link for link in links
              if link.kind is dl.DeferredLinkKind.STRUCT_TYPE_FEATURES_RS)
    assert rs.owner_guid == "type-1"
    assert "feat-a" in rs.endpoint_guids


def test_empty_infl_map_emits_schedule_sentinel():
    links = dl.links_from_bindings(feature_category_links={})
    infl = [link for link in links
            if link.kind is dl.DeferredLinkKind.INFL_FEATURE_LINKS]
    assert len(infl) == 1
    assert infl[0].owner_guid == dl._SCHEDULE_INFL_FEATURE_LINKS


# ---------------------------------------------------------------------------
# apply
# ---------------------------------------------------------------------------

def test_apply_runs_remaining_kinds_in_schedule_order(monkeypatch):
    calls = []

    def _track(name):
        def _fn(*_a, **_k):
            calls.append(name)
            return []
        return _fn

    monkeypatch.setattr(categories, "_run_infl_feature_link_pass",
                        _track("infl"))
    monkeypatch.setattr(categories, "_reconcile_deferred_infl_pairs",
                        lambda *_a, **_k: None)
    monkeypatch.setattr(categories, "_run_complex_feature_type_ra_pass",
                        _track("type_ra"))
    monkeypatch.setattr(categories, "_run_struct_type_features_rs_pass",
                        _track("features_rs"))
    monkeypatch.setattr(categories, "_run_late_rule_ref_repair_pass",
                        _track("late"))
    monkeypatch.setattr(categories, "_run_ref_repoint_pass",
                        _track("repoint"))

    links = dl.links_from_bindings(
        feature_category_links={"pos-1": ["feat-a"]},
        complex_feature_type_refs={"cfeat-1": "type-1"},
        struct_type_feature_refs={
            "type-1": {"system": "ms", "label": "T",
                       "members": (("feat-a", "A"),)},
        },
        include_late_rule_refs=True,
        include_ref_repoint=True,
        ref_repoint_rows=(),
    )
    plan = types.SimpleNamespace(
        identity_remap={},
        selection=types.SimpleNamespace(repoint_stale_refs=True),
        feature_category_links={},
        complex_feature_type_refs={},
        struct_type_feature_refs={},
        msa_owner_entry={},
    )
    ctx = _ctx(plan)
    result = dl.apply(links, target=object(), context=ctx)
    assert calls == ["infl", "type_ra", "features_rs", "late", "repoint"]
    assert result.applied_count >= 1
    assert result.failures == ()


def test_apply_continues_after_kind_failure(monkeypatch):
    calls = []

    def _boom(*_a, **_k):
        calls.append("type_ra")
        raise RuntimeError("type_ra boom")

    def _ok(name):
        def _fn(*_a, **_k):
            calls.append(name)
            return []
        return _fn

    monkeypatch.setattr(categories, "_run_complex_feature_type_ra_pass", _boom)
    monkeypatch.setattr(categories, "_run_struct_type_features_rs_pass",
                        _ok("features_rs"))
    monkeypatch.setattr(categories, "_run_late_rule_ref_repair_pass",
                        _ok("late"))

    links = (
        dl.DeferredLink(
            kind=dl.DeferredLinkKind.COMPLEX_FEATURE_TYPE_RA,
            owner_guid="cfeat-1",
            endpoint_guids=("type-1",),
            attr="TypeRA",
            payload={"type_guid": "type-1"},
        ),
        dl.DeferredLink(
            kind=dl.DeferredLinkKind.STRUCT_TYPE_FEATURES_RS,
            owner_guid="type-1",
            endpoint_guids=("feat-a",),
            attr="FeaturesRS",
            payload={"system": "ms", "label": "T",
                     "members": [["feat-a", "A"]]},
        ),
        dl.DeferredLink(
            kind=dl.DeferredLinkKind.LATE_RULE_REFS,
            owner_guid=dl._SCHEDULE_LATE_RULE_REFS,
            label="late rule refs",
        ),
    )
    ctx = _ctx(types.SimpleNamespace(
        identity_remap={}, selection=None,
        complex_feature_type_refs={}, struct_type_feature_refs={},
    ))
    result = dl.apply(links, target=object(), context=ctx)
    assert calls == ["type_ra", "features_rs", "late"]
    assert any(f.kind is dl.DeferredLinkKind.COMPLEX_FEATURE_TYPE_RA
               for f in result.failures)
    assert result.applied_count >= 1


def test_preview_lines_include_remaining_kinds():
    links = dl.links_from_bindings(
        feature_category_links={"pos-1": ["feat-a"]},
        complex_feature_type_refs={"cfeat-1": "type-1"},
        struct_type_feature_refs={
            "type-1": {"system": "ms", "label": "T",
                       "members": (("feat-a", "A"),)},
        },
        include_late_rule_refs=True,
        include_ref_repoint=True,
        ref_repoint_rows=(
            ("allo-1", "allo", "repoint",
             types.SimpleNamespace(guid="pos-9"), object()),
        ),
    )
    lines = dl.preview_lines(links)
    joined = "\n".join(lines)
    assert "infl_feature_links" in joined
    assert "complex_feature_type_ra" in joined
    assert "struct_type_features_rs" in joined
    assert "late_rule_refs" in joined
    assert "ref_repoint" in joined


def test_render_preview_extra_lines_includes_deferred_remaining():
    links = dl.links_from_bindings(
        feature_category_links={"pos-1": ["feat-a"]},
        complex_feature_type_refs={"cfeat-1": "type-1"},
        include_late_rule_refs=True,
    )
    plan = RunPlan(
        context=_ctx(),
        selection=Selection(categories={GrammarCategory.STEMS: True}),
        ws_mapping=WSMapping(entries=()),
        deferred_links=links,
        feature_category_links={"pos-1": ["feat-a"]},
        complex_feature_type_refs={"cfeat-1": "type-1"},
    )
    lines = preview.render_preview_extra_lines(plan)
    assert any(line.startswith("[deferred] infl_feature_links")
               for line in lines)
    assert any(line.startswith("[deferred] complex_feature_type_ra")
               for line in lines)
    assert any(line.startswith("[deferred] late_rule_refs")
               for line in lines)


def test_ensure_stubs_are_noop_and_execute_uses_deferred_links():
    body = inspect.getsource(transfer.execute)
    assert "_apply_deferred_links(" in body
    assert "_ensure_infl_feature_links(exec_ctx" not in body
    assert "_ensure_complex_feature_type_ra(exec_ctx" not in body
    assert "_ensure_struct_type_features_rs(exec_ctx" not in body
    assert "_ensure_late_rule_refs(exec_ctx" not in body
    assert "_ensure_ref_repoint(exec_ctx" not in body

    class _Ctx:
        pass

    ctx = _Ctx()
    transfer._ensure_infl_feature_links(ctx, object(), None, [])
    transfer._ensure_complex_feature_type_ra(ctx, object(), [])
    transfer._ensure_struct_type_features_rs(ctx, object(), [])
    transfer._ensure_late_rule_refs(ctx, object(), [])
    transfer._ensure_ref_repoint(ctx, object(), [])
    assert not hasattr(ctx, "_did_infl_feature_link_ensure")
    assert not hasattr(ctx, "_did_complex_type_ra")
    assert not hasattr(ctx, "_did_struct_type_features_rs")
    assert not hasattr(ctx, "_did_late_rule_refs")
    assert not hasattr(ctx, "_did_ref_repoint")
