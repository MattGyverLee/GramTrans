"""Issue #292: owner feat-strucs + matched NC segments behind deferred_links.

Covers SCHEDULE growth after 17.1 kinds, plan/apply, Preview lines, dual-fire
removal of residual `_ensure_owner_feat_strucs` / `_ensure_matched_nc_segments`,
and partial-failure continuation.
"""
from __future__ import annotations

import inspect
import types

from gramtrans.Lib import categories, deferred_links as dl, preview, transfer
from gramtrans.Lib.models import (
    GrammarCategory,
    MatchBasis,
    MatchBasisRecord,
    PlannedOverwrite,
    RunContext,
    RunPlan,
    Selection,
    WSMapping,
)


# ---------------------------------------------------------------------------
# Fakes
# ---------------------------------------------------------------------------

class _Obj:
    def __init__(self, guid):
        self.guid = guid


class _FakeTarget:
    def __init__(self, registry):
        self._registry = dict(registry)

    def get_object_by_guid(self, guid):
        return self._registry.get(guid)


class _Spec:
    def __init__(self, guid, feature, value):
        self.guid = guid
        self.FeatureRA = _Obj(feature) if feature else None
        self.ValueRA = _Obj(value) if value else None


class _Struc:
    def __init__(self, guid, specs, type_guid=None):
        self.guid = guid
        self.FeatureSpecsOC = list(specs)
        self.TypeRA = _Obj(type_guid) if type_guid else None


class _SrcMSA:
    def __init__(self, guid, **strucs):
        self.guid = guid
        for attr in ("MsFeaturesOA", "FromMsFeaturesOA", "ToMsFeaturesOA",
                     "InflFeatsOA"):
            setattr(self, attr, strucs.get(attr))


class _SrcEntry:
    def __init__(self, guid, msas):
        self.guid = guid
        self.MorphoSyntaxAnalysesOC = list(msas)
        self.AlternateFormsOS = []
        self.LexemeFormOA = None


class _SrcHandle:
    def __init__(self, entries):
        self.LangProject = types.SimpleNamespace(
            LexDbOA=types.SimpleNamespace(Entries=list(entries)))


def _ctx(plan=None, source=None):
    ctx = RunContext(
        source_handle=source if source is not None else object(),
        source_project_name="Src",
        source_project_path="/src", target_handle=object(),
        target_project_name="Tgt", target_project_path="/tgt",
        run_id="GT-20261204-292000", started_at="2026-12-04T00:00:00",
    )
    if plan is not None:
        object.__setattr__(ctx, "_run_plan", plan)
    object.__setattr__(ctx, "_exec_skips", [])
    object.__setattr__(ctx, "_affix_slot_links", [])
    object.__setattr__(ctx, "_dropped", [])
    object.__setattr__(ctx, "_copy_set", {})
    return ctx


def _matched_nc_overwrite(src="src-vowels", tgt="tgt-vowels"):
    return PlannedOverwrite(
        category=GrammarCategory.NATURAL_CLASSES,
        source_guid=src,
        target_guid=tgt,
        summary="Vowels",
        match_via="natural_key",
        write_mode="merge",
        match_basis=MatchBasisRecord(
            basis=MatchBasis.NATURAL_KEY,
            object_class="PhNCSegments",
            key_expression="Name",
            key_value="Vowels",
            source_guid=src,
            target_guid=tgt,
            candidate_count=1,
        ),
    )


# ---------------------------------------------------------------------------
# SCHEDULE + links_from_bindings
# ---------------------------------------------------------------------------

def test_schedule_appends_owner_feat_and_matched_nc_after_171():
    # #293 appends ENTRYREF_* after these; assert relative order, not exact
    # equality of the whole SCHEDULE tuple.
    assert dl.SCHEDULE[:4] == (
        dl.DeferredLinkKind.MSA_SLOTS,
        dl.DeferredLinkKind.MSA_INFL_FEATS,
        dl.DeferredLinkKind.OWNER_FEAT_STRUCS,
        dl.DeferredLinkKind.MATCHED_NC_SEGMENTS,
    )
    assert dl.SCHEDULE.index(dl.DeferredLinkKind.MSA_INFL_FEATS) < (
        dl.SCHEDULE.index(dl.DeferredLinkKind.OWNER_FEAT_STRUCS))
    assert dl.SCHEDULE.index(dl.DeferredLinkKind.OWNER_FEAT_STRUCS) < (
        dl.SCHEDULE.index(dl.DeferredLinkKind.MATCHED_NC_SEGMENTS))


def test_links_from_bindings_emits_feat_struc_and_matched_nc():
    feat_key = preview.feat_struc_binding_key("msa-1", "MsFeaturesOA")
    links = dl.links_from_bindings(
        owner_entry={"msa-1": "entry-1"},
        msa_feat_struc_bindings={
            feat_key: {
                "owner_guid": "msa-1", "attr": "MsFeaturesOA",
                "struc_guid": "s1", "type_guid": "",
                "specs": [{"spec_guid": "sp", "feature": "f1", "value": "v1"}],
            },
        },
        matched_nc_overwrites=(_matched_nc_overwrite(),),
    )
    kinds = [link.kind for link in links]
    assert dl.DeferredLinkKind.OWNER_FEAT_STRUCS in kinds
    assert dl.DeferredLinkKind.MATCHED_NC_SEGMENTS in kinds
    feat = next(link for link in links
                if link.kind is dl.DeferredLinkKind.OWNER_FEAT_STRUCS)
    assert feat.owner_guid == "msa-1"
    assert feat.attr == "MsFeaturesOA"
    assert feat.payload.get("entry_guid") == "entry-1"
    assert "f1" in feat.endpoint_guids
    nc = next(link for link in links
              if link.kind is dl.DeferredLinkKind.MATCHED_NC_SEGMENTS)
    assert nc.owner_guid == "src-vowels"
    assert nc.payload["target_guid"] == "tgt-vowels"


def test_plan_gathers_owner_feat_strucs_from_source():
    src = _SrcHandle([
        _SrcEntry("entry-1", [
            _SrcMSA("msa-1", MsFeaturesOA=_Struc(
                "struc-1", [_Spec("sp-1", "feat-1", "val-1")])),
        ]),
    ])
    links = dl.plan(src, target=object())
    kinds = [link.kind for link in links]
    assert dl.DeferredLinkKind.OWNER_FEAT_STRUCS in kinds
    feat = next(link for link in links
                if link.kind is dl.DeferredLinkKind.OWNER_FEAT_STRUCS)
    assert feat.owner_guid == "msa-1"
    assert feat.attr == "MsFeaturesOA"


# ---------------------------------------------------------------------------
# apply
# ---------------------------------------------------------------------------

def test_apply_wires_owner_feat_strucs_once():
    """Target MoStemMsa receives MsFeaturesOA from deferred link payload."""
    # Reuse the duck path in categories._wire_owner_feat_strucs via a
    # FakeTarget that resolves the owner; feature endpoints must exist too.
    class _TgtMSA:
        def __init__(self, guid):
            self.guid = guid
            self.MsFeaturesOA = None
            self.ClassName = "MoStemMsa"

    msa = _TgtMSA("msa-1")
    target = _FakeTarget({
        "msa-1": msa, "feat-1": _Obj("feat-1"), "val-1": _Obj("val-1"),
        "entry-1": _Obj("entry-1"),
    })
    feat_key = preview.feat_struc_binding_key("msa-1", "MsFeaturesOA")
    links = dl.links_from_bindings(
        owner_entry={"msa-1": "entry-1"},
        msa_feat_struc_bindings={
            feat_key: {
                "owner_guid": "msa-1", "attr": "MsFeaturesOA",
                "struc_guid": "struc-1", "type_guid": "",
                "specs": [{"spec_guid": "sp-1", "feature": "feat-1",
                           "value": "val-1"}],
            },
        },
    )
    plan = types.SimpleNamespace(
        identity_remap={},
        msa_owner_entry={"msa-1": "entry-1"},
        deferred_links=links,
    )
    ctx = _ctx(plan)
    result = dl.apply(links, target, context=ctx)
    assert msa.MsFeaturesOA is not None
    pairs = {
        (cv.FeatureRA.guid, cv.ValueRA.guid)
        for cv in msa.MsFeaturesOA.FeatureSpecsOC
    }
    assert pairs == {("feat-1", "val-1")}
    assert result.applied_count >= 1


def test_apply_matched_nc_continues_after_feat_struc_failure(monkeypatch):
    """Partial failure: feat-struc raise must not abort matched-NC kind."""
    calls = []

    def _boom(*_a, **_k):
        calls.append("feat")
        raise RuntimeError("feat boom")

    def _ok(*_a, **_k):
        calls.append("nc")
        return []

    monkeypatch.setattr(categories, "_wire_owner_feat_strucs", _boom)
    monkeypatch.setattr(categories, "_wire_matched_nc_segments", _ok)

    links = (
        dl.DeferredLink(
            kind=dl.DeferredLinkKind.OWNER_FEAT_STRUCS,
            owner_guid="msa-1", attr="MsFeaturesOA",
            payload={"owner_guid": "msa-1", "attr": "MsFeaturesOA",
                     "struc_guid": "s", "type_guid": "", "specs": []},
        ),
        dl.DeferredLink(
            kind=dl.DeferredLinkKind.MATCHED_NC_SEGMENTS,
            owner_guid="src-vowels", attr="SegmentsRC",
            payload={"target_guid": "tgt-vowels"},
        ),
    )
    ctx = _ctx(types.SimpleNamespace(identity_remap={}, msa_owner_entry={}))
    result = dl.apply(links, target=object(), context=ctx)
    assert calls == ["feat", "nc"]
    assert any(f.kind is dl.DeferredLinkKind.OWNER_FEAT_STRUCS
               for f in result.failures)
    assert result.applied_count >= 1  # matched NC counted


def test_preview_lines_include_new_kinds():
    feat_key = preview.feat_struc_binding_key("msa-1", "MsFeaturesOA")
    links = dl.links_from_bindings(
        msa_feat_struc_bindings={
            feat_key: {
                "owner_guid": "msa-1", "attr": "MsFeaturesOA",
                "struc_guid": "s", "type_guid": "",
                "specs": [{"spec_guid": "sp", "feature": "f", "value": "v"}],
            },
        },
        matched_nc_overwrites=(_matched_nc_overwrite(),),
    )
    lines = dl.preview_lines(links)
    assert any("owner_feat_strucs" in line for line in lines)
    assert any("matched_nc_segments" in line for line in lines)


def test_render_preview_extra_lines_includes_feat_and_nc():
    feat_key = preview.feat_struc_binding_key("msa-1", "MsFeaturesOA")
    links = dl.links_from_bindings(
        msa_feat_struc_bindings={
            feat_key: {
                "owner_guid": "msa-1", "attr": "MsFeaturesOA",
                "struc_guid": "s", "type_guid": "", "specs": [
                    {"spec_guid": "sp", "feature": "f", "value": "v"}],
            },
        },
        matched_nc_overwrites=(_matched_nc_overwrite(),),
    )
    plan = RunPlan(
        context=_ctx(),
        selection=Selection(categories={GrammarCategory.STEMS: True}),
        ws_mapping=WSMapping(entries=()),
        deferred_links=links,
    )
    lines = preview.render_preview_extra_lines(plan)
    assert any(line.startswith("[deferred] owner_feat_strucs") for line in lines)
    assert any(line.startswith("[deferred] matched_nc_segments") for line in lines)


def test_ensure_stubs_are_noop_and_execute_uses_deferred_links():
    """Dual fire gone: residual ensure stubs do nothing; execute calls apply."""
    body = inspect.getsource(transfer.execute)
    assert "_apply_deferred_links(" in body
    # No live call of the migrated ensure helpers from execute.
    assert "_ensure_owner_feat_strucs(exec_ctx" not in body
    assert "_ensure_matched_nc_segments(exec_ctx" not in body

    # Stubs still exist for monkeypatch compatibility but are no-ops.
    class _Ctx:
        pass

    ctx = _Ctx()
    transfer._ensure_owner_feat_strucs(ctx, object(), None, [])
    transfer._ensure_matched_nc_segments(ctx, object(), [])
    assert not hasattr(ctx, "_did_owner_feat_strucs")
    assert not hasattr(ctx, "_did_matched_nc_segments")
